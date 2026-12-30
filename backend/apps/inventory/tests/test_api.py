"""API du stock : saisie, validation, idempotence, filtres, nombre de requêtes."""

from __future__ import annotations

from typing import Any

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext

from apps.accounts.models import User
from apps.accounts.tests.factories import AdminFactory, ClientFactory, GestionnaireFactory
from apps.catalog.tests.factories import ProduitFactory
from apps.inventory.models import MouvementStock, TypeMouvement
from apps.inventory.services import (
    corriger_mouvement,
    definir_seuil,
    enregistrer_mouvement,
    magasin,
)
from apps.inventory.tests.factories import approvisionner, emplacement_livreur, solde

pytestmark = pytest.mark.django_db

EMPLACEMENTS = "/api/v1/locations/"
STOCKS = "/api/v1/stocks/"
SEUIL = "/api/v1/stocks/threshold/"
MOUVEMENTS = "/api/v1/stock-movements/"
ALERTES = "/api/v1/stock-alerts/"


@pytest.fixture
def gestionnaire() -> User:
    return GestionnaireFactory()


@pytest.fixture
def api(client_de: Any, gestionnaire: User) -> Any:
    return client_de(gestionnaire)


@pytest.mark.parametrize(
    ("type_mouvement", "source", "destination", "attendu"),
    [
        ("ENTREE", None, "magasin", (13, 0)),
        ("SORTIE", "magasin", None, (7, 0)),
        ("TRANSFERT", "magasin", "livreur", (7, 0)),
        ("AJUSTEMENT", "magasin", None, (7, 0)),
        ("AJUSTEMENT", None, "magasin", (13, 0)),
    ],
)
def test_saisie_des_mouvements_manuels(  # noqa: PLR0917
    api: Any,
    gestionnaire: User,
    type_mouvement: str,
    source: str | None,
    destination: str | None,
    attendu: tuple[int, int],
) -> None:
    article = ProduitFactory()
    approvisionner(article, 10)
    lieux = {"magasin": magasin().pk, "livreur": emplacement_livreur().pk}
    corps = {"type": type_mouvement, "article": article.pk, "quantite": 3, "motif": "Saisie"}
    if source:
        corps["source"] = lieux[source]
    if destination:
        corps["destination"] = lieux[destination]
    reponse = api.post(MOUVEMENTS, corps, format="json")
    assert reponse.status_code == 201
    rendu = reponse.json()
    assert (rendu["type"], rendu["quantite"], rendu["motif"]) == (type_mouvement, 3, "Saisie")
    assert rendu["auteur"] == str(gestionnaire.pk)
    assert rendu["article"]["id"] == article.pk
    assert solde(article) == attendu


@pytest.mark.parametrize(
    "type_mouvement",
    ["RESERVATION", "LIBERATION", "LIVRAISON", "RECUPERATION_VIDES", "CORRECTION"],
)
def test_types_de_commande_refuses_par_l_api(api: Any, type_mouvement: str) -> None:
    article = ProduitFactory()
    approvisionner(article, 10)
    corps = {
        "type": type_mouvement,
        "article": article.pk,
        "quantite": 1,
        "source": magasin().pk,
        "motif": "X",
    }
    reponse = api.post(MOUVEMENTS, corps, format="json")
    assert reponse.status_code == 400
    assert reponse.json()["errors"][0]["champ"] == "type"


@pytest.mark.parametrize("quantite", [0, -1, 1_000_001, 10**12, 1.5, "abc", None])
def test_quantite_hors_bornes_refusee(api: Any, quantite: Any) -> None:
    corps = {
        "type": "ENTREE",
        "article": ProduitFactory().pk,
        "quantite": quantite,
        "destination": magasin().pk,
    }
    reponse = api.post(MOUVEMENTS, corps, format="json")
    assert reponse.status_code == 400
    assert not MouvementStock.objects.exists()


def test_rg12_stock_insuffisant_409(api: Any) -> None:
    article = ProduitFactory()
    approvisionner(article, 2)
    corps = {"type": "SORTIE", "article": article.pk, "quantite": 3, "source": magasin().pk}
    reponse = api.post(MOUVEMENTS, corps, format="json")
    assert reponse.status_code == 409
    assert reponse.json()["code"] == "STOCK_INSUFFISANT"
    assert reponse.json()["libre"] == 2


def test_double_envoi_ne_cree_qu_un_mouvement(api: Any) -> None:
    article = ProduitFactory()
    corps = {"type": "ENTREE", "article": article.pk, "quantite": 5, "destination": magasin().pk}
    premiere, seconde = (
        api.post(MOUVEMENTS, corps, format="json", HTTP_IDEMPOTENCY_KEY="saisie-1")
        for _ in range(2)
    )
    assert (premiere.status_code, seconde.status_code) == (201, 201)
    assert premiere.json() == seconde.json()
    assert solde(article) == (5, 0)

    url = f"{MOUVEMENTS}{premiere.json()['id']}/correct/"
    corrections = [
        api.post(url, {"motif": "Erreur"}, format="json", HTTP_IDEMPOTENCY_KEY="corr-1")
        for _ in range(2)
    ]
    assert [r.status_code for r in corrections] == [201, 201]
    assert corrections[0].json() == corrections[1].json()
    assert MouvementStock.objects.count() == 2


def test_correction_par_l_api(api: Any) -> None:
    article = ProduitFactory()
    approvisionner(article, 5)
    original = MouvementStock.objects.get()
    url = f"{MOUVEMENTS}{original.pk}/correct/"
    assert api.post(url, {}, format="json").status_code == 400
    assert api.post(url, {"motif": "   "}, format="json").status_code == 400
    reponse = api.post(url, {"motif": "Erreur"}, format="json")
    assert reponse.status_code == 201
    assert reponse.json()["corrige"] == original.pk
    detail = api.get(f"{MOUVEMENTS}{original.pk}/").json()
    assert detail["correction"] == reponse.json()["id"]
    assert api.post(url, {"motif": "Encore"}, format="json").status_code == 409


def test_mouvement_ni_modifiable_ni_supprimable(client_de: Any) -> None:
    approvisionner(ProduitFactory(), 5)
    url = f"{MOUVEMENTS}{MouvementStock.objects.get().pk}/"
    api = client_de(AdminFactory())
    for methode in ("patch", "put", "delete"):
        assert getattr(api, methode)(url, {"quantite": 1}, format="json").status_code == 405


def test_auteur_impose_par_le_serveur(api: Any, gestionnaire: User) -> None:
    corps = {
        "type": "ENTREE",
        "article": ProduitFactory().pk,
        "quantite": 1,
        "destination": magasin().pk,
        "auteur": str(ClientFactory().pk),
    }
    assert api.post(MOUVEMENTS, corps, format="json").json()["auteur"] == str(gestionnaire.pk)


def test_reglage_du_seuil(api: Any) -> None:
    article = ProduitFactory()
    corps: dict[str, Any] = {"emplacement": magasin().pk, "article": article.pk, "seuil": 5}
    reponse = api.put(SEUIL, corps, format="json")
    assert reponse.status_code == 200
    rendu = reponse.json()
    assert (rendu["seuil"], rendu["quantite"], rendu["libre"]) == (5, 0, 0)
    assert api.get(ALERTES, {"active": "true"}).json()["count"] == 1
    assert api.put(SEUIL, corps | {"seuil": None}, format="json").json()["seuil"] is None
    assert api.get(ALERTES, {"active": "true"}).json()["count"] == 0
    assert api.get(ALERTES, {"active": "false"}).json()["count"] == 1


@pytest.mark.parametrize("seuil", [-1, 10**12, "abc"])
def test_seuil_invalide_refuse(api: Any, seuil: Any) -> None:
    corps = {"emplacement": magasin().pk, "article": ProduitFactory().pk, "seuil": seuil}
    assert api.put(SEUIL, corps, format="json").status_code == 400


def test_filtres(api: Any, gestionnaire: User) -> None:
    eau, jus = ProduitFactory(nom="Eau"), ProduitFactory(nom="Jus")
    livreur = emplacement_livreur()
    approvisionner(eau, 10)
    approvisionner(jus, 3)
    enregistrer_mouvement(
        type_mouvement=TypeMouvement.TRANSFERT,
        article=eau,
        quantite=4,
        auteur=gestionnaire,
        source=magasin(),
        destination=livreur,
    )
    definir_seuil(gestionnaire, magasin(), jus, 5)

    def nombre(url: str, **filtres: Any) -> int:
        total: int = api.get(url, filtres).json()["count"]
        return total

    assert nombre(STOCKS) == 3
    assert nombre(STOCKS, emplacement=livreur.pk) == 1
    assert nombre(STOCKS, article=eau.pk) == 2
    assert nombre(STOCKS, sous_seuil="true") == 1
    assert nombre(STOCKS, sous_seuil="false") == 2
    assert nombre(MOUVEMENTS) == 3
    assert nombre(MOUVEMENTS, article=eau.pk) == 2
    assert nombre(MOUVEMENTS, emplacement=livreur.pk) == 1
    assert nombre(MOUVEMENTS, emplacement=magasin().pk) == 3
    assert nombre(MOUVEMENTS, type="TRANSFERT") == 1
    assert nombre(MOUVEMENTS, depuis="2000-01-01T00:00:00Z") == 3
    assert nombre(MOUVEMENTS, jusqua="2000-01-01T00:00:00Z") == 0


@pytest.mark.parametrize("url", [EMPLACEMENTS, STOCKS, MOUVEMENTS, ALERTES])
def test_listes_a_nombre_de_requetes_constant(api: Any, gestionnaire: User, url: str) -> None:
    def remplir() -> None:
        article, livreur = ProduitFactory(), emplacement_livreur()
        approvisionner(article, 2, livreur)
        definir_seuil(gestionnaire, livreur, article, 5)
        corriger_mouvement(
            gestionnaire, MouvementStock.objects.filter(article=article).get(), "Essai"
        )

    def compter() -> int:
        with CaptureQueriesContext(connection) as requetes:
            assert api.get(url).status_code == 200
        return len(requetes)

    remplir()
    avec_un = compter()
    for _ in range(9):
        remplir()
    assert compter() == avec_un


def test_identifiant_demesure_sans_erreur_interne(api: Any) -> None:
    corps = {"type": "ENTREE", "article": 10**30, "quantite": 1, "destination": magasin().pk}
    assert api.post(MOUVEMENTS, corps, format="json").status_code == 400
    for url in (STOCKS, MOUVEMENTS, ALERTES):
        reponse = api.get(url, {"emplacement": 10**30})
        assert reponse.status_code == 200, url
        assert reponse.json()["count"] == 0
