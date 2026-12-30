"""API du catalogue : droits, validation, audit."""

from __future__ import annotations

from typing import Any

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from rest_framework.test import APIClient

from apps.accounts.tests.factories import (
    AdminFactory,
    ClientFactory,
    GestionnaireFactory,
    LivreurFactory,
)
from apps.audit.models import JournalAudit
from apps.catalog.models import Produit
from apps.catalog.tests.factories import EmballageFactory, ProduitFactory

pytestmark = pytest.mark.django_db

PRODUITS = "/api/v1/products/"
EMBALLAGES = "/api/v1/packagings/"


def test_gestionnaire_cree_un_produit(client_de: Any) -> None:
    emballage = EmballageFactory(nom="Casier 24", montant_consigne=2500)
    reponse = client_de(GestionnaireFactory()).post(
        PRODUITS,
        {"nom": "Bière 65 cl", "prix": 6000, "emballage": emballage.pk, "emballages_par_unite": 1},
        format="json",
    )
    assert reponse.status_code == 201
    corps = reponse.json()
    assert corps["prix"] == 6000
    assert corps["actif"] is True
    assert corps["emballage"] == {
        "id": emballage.pk,
        "nom": "Casier 24",
        "montant_consigne": 2500,
    }
    entree = JournalAudit.objects.get(action="ARTICLE_CREE")
    assert entree.entite_id == str(corps["id"])


def test_gestionnaire_gere_les_emballages(client_de: Any) -> None:
    api = client_de(GestionnaireFactory())
    cree = api.post(EMBALLAGES, {"nom": "Bonbonne", "montant_consigne": 3000}, format="json")
    assert cree.status_code == 201
    url = f"{EMBALLAGES}{cree.json()['id']}/"
    modifie = api.patch(url, {"montant_consigne": 3500}, format="json")
    assert modifie.status_code == 200
    assert api.get(url).json()["montant_consigne"] == 3500


@pytest.mark.parametrize("fabrique", [ClientFactory, LivreurFactory])
def test_client_et_livreur_ne_voient_que_les_actifs(client_de: Any, fabrique: Any) -> None:
    actif, inactif = ProduitFactory(), ProduitFactory(actif=False)
    api = client_de(fabrique())
    assert [p["id"] for p in api.get(PRODUITS).json()["results"]] == [actif.pk]
    assert api.get(PRODUITS, {"actif": "false"}).json()["results"] == []
    assert api.get(f"{PRODUITS}{inactif.pk}/").status_code == 404
    emballage_inactif = EmballageFactory(actif=False)
    assert api.get(f"{EMBALLAGES}{emballage_inactif.pk}/").status_code == 404


def test_gestionnaire_voit_et_filtre_les_inactifs(client_de: Any) -> None:
    ProduitFactory(nom="Eau 1 L")
    inactif = ProduitFactory(nom="Eau gazeuse", actif=False)
    api = client_de(GestionnaireFactory())
    assert api.get(PRODUITS, {"recherche": "eau"}).json()["count"] == 2
    assert api.get(PRODUITS, {"recherche": "bière"}).json()["count"] == 0
    resultats = api.get(PRODUITS, {"actif": "false"}).json()["results"]
    assert [p["id"] for p in resultats] == [inactif.pk]


@pytest.mark.parametrize("fabrique", [ClientFactory, LivreurFactory])
def test_client_et_livreur_ne_peuvent_pas_ecrire(client_de: Any, fabrique: Any) -> None:
    api = client_de(fabrique())
    for url, article in ((PRODUITS, ProduitFactory()), (EMBALLAGES, EmballageFactory())):
        assert api.post(url, {"nom": "X"}, format="json").status_code == 403
        assert api.patch(f"{url}{article.pk}/", {"nom": "X"}, format="json").status_code == 403


def test_anonyme_refuse(api_client: APIClient) -> None:
    assert api_client.get(PRODUITS).status_code == 401
    assert api_client.get(EMBALLAGES).status_code == 401
    assert api_client.post(PRODUITS, {}, format="json").status_code == 401


def test_suppression_impossible(client_de: Any) -> None:
    api = client_de(AdminFactory())
    assert api.delete(f"{PRODUITS}{ProduitFactory().pk}/").status_code == 405
    assert api.delete(f"{EMBALLAGES}{EmballageFactory().pk}/").status_code == 405


def test_nom_en_double_refuse(client_de: Any) -> None:
    ProduitFactory(nom="Eau 1 L")
    autre = ProduitFactory(nom="Jus")
    api = client_de(GestionnaireFactory())
    creation = api.post(PRODUITS, {"nom": "EAU 1 L", "prix": 500}, format="json")
    modification = api.patch(f"{PRODUITS}{autre.pk}/", {"nom": "eau 1 l"}, format="json")
    for reponse in (creation, modification):
        assert reponse.status_code == 400
        assert reponse.json()["errors"][0]["champ"] == "nom"


@pytest.mark.parametrize("prix", [0, -1, 10**12, 12.5, None])
def test_prix_invalide_refuse(client_de: Any, prix: Any) -> None:
    reponse = client_de(GestionnaireFactory()).post(
        PRODUITS, {"nom": "Eau", "prix": prix}, format="json"
    )
    assert reponse.status_code == 400


def test_consigne_incomplete_refusee_par_l_api(client_de: Any) -> None:
    produit = ProduitFactory()
    reponse = client_de(GestionnaireFactory()).patch(
        f"{PRODUITS}{produit.pk}/", {"emballages_par_unite": 2}, format="json"
    )
    assert reponse.status_code == 400
    assert reponse.json()["errors"][0]["champ"] == "emballage"


def test_modification_journalise_les_champs_changes(client_de: Any) -> None:
    produit = ProduitFactory(nom="Eau", prix=500)
    api = client_de(GestionnaireFactory())
    url = f"{PRODUITS}{produit.pk}/"
    assert api.patch(url, {"nom": "Eau", "prix": 600}, format="json").json()["prix"] == 600
    assert JournalAudit.objects.get(action="ARTICLE_MODIFIE").details == {"champs": ["prix"]}
    api.patch(url, {"prix": 600}, format="json")  # rien ne change : rien de journalisé
    assert JournalAudit.objects.filter(action="ARTICLE_MODIFIE").count() == 1
    assert Produit.objects.get().prix == 600


def test_liste_a_nombre_de_requetes_constant(client_de: Any) -> None:
    api = client_de(ClientFactory())

    def compter() -> int:
        with CaptureQueriesContext(
            connection,
        ) as requetes:
            assert api.get(PRODUITS).status_code == 200
        return len(requetes)

    ProduitFactory(emballage=EmballageFactory(), emballages_par_unite=1)
    avec_un = compter()
    for _ in range(9):
        ProduitFactory(emballage=EmballageFactory(), emballages_par_unite=1)
    assert compter() == avec_un
