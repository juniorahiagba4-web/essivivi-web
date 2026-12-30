"""Autorisation sur le stock : le livreur ne voit que le sien, le client rien."""

from __future__ import annotations

from typing import Any

import pytest
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.accounts.tests.factories import ClientFactory, GestionnaireFactory, LivreurFactory
from apps.catalog.models import Article
from apps.catalog.tests.factories import ProduitFactory
from apps.inventory.models import Alerte, Emplacement, MouvementStock, Stock
from apps.inventory.selectors import alertes_visibles, emplacements_visibles, stocks_visibles
from apps.inventory.services import definir_seuil, emplacement_de, magasin
from apps.inventory.tests.factories import approvisionner

pytestmark = pytest.mark.django_db

LISTES = ("/api/v1/locations/", "/api/v1/stocks/", "/api/v1/stock-alerts/")


@pytest.fixture
def article() -> Article:
    return ProduitFactory()


@pytest.fixture
def livreur(article: Article) -> User:
    user = LivreurFactory()
    _garnir(article, emplacement_de(user.profil_livreur))
    return user


@pytest.fixture
def autre(article: Article) -> Emplacement:
    lieu = emplacement_de(LivreurFactory().profil_livreur)
    _garnir(article, lieu)
    _garnir(article, magasin())
    return lieu


def _garnir(article: Article, lieu: Emplacement) -> None:
    approvisionner(article, 2, lieu)
    definir_seuil(GestionnaireFactory(), lieu, article, 5)


def _ecritures(article: Article) -> list[tuple[str, str, dict[str, Any]]]:
    mouvement = MouvementStock.objects.first()
    assert mouvement is not None
    corps = {"article": article.pk, "quantite": 1, "type": "ENTREE", "destination": magasin().pk}
    seuil = {"article": article.pk, "emplacement": magasin().pk, "seuil": 1}
    return [
        ("get", "/api/v1/stock-movements/", {}),
        ("get", f"/api/v1/stock-movements/{mouvement.pk}/", {}),
        ("post", "/api/v1/stock-movements/", corps),
        ("post", f"/api/v1/stock-movements/{mouvement.pk}/correct/", {"motif": "X"}),
        ("put", "/api/v1/stocks/threshold/", seuil),
    ]


def test_livreur_ne_voit_que_son_stock_ses_alertes_et_son_emplacement(
    client_de: Any, livreur: User, autre: Emplacement
) -> None:
    api = client_de(livreur)
    lieu = emplacement_de(livreur.profil_livreur)
    lieux, stocks, alertes = (api.get(url).json()["results"] for url in LISTES)
    assert [e["id"] for e in lieux] == [lieu.pk]
    assert [s["emplacement"]["id"] for s in stocks] == [lieu.pk]
    assert [a["emplacement"]["id"] for a in alertes] == [lieu.pk]


def test_livreur_ne_lit_pas_le_detail_d_un_autre(
    client_de: Any, livreur: User, autre: Emplacement
) -> None:
    api = client_de(livreur)
    stock = Stock.objects.get(emplacement=autre)
    alerte = Alerte.objects.get(stock=stock)
    for url, pk in zip(LISTES, (autre.pk, stock.pk, alerte.pk), strict=True):
        assert api.get(f"{url}{pk}/").status_code == 404
        le_sien = api.get(url).json()["results"][0]["id"]
        assert api.get(f"{url}{le_sien}/").status_code == 200


def test_livreur_ne_contourne_pas_par_filtre(
    client_de: Any, livreur: User, autre: Emplacement
) -> None:
    api = client_de(livreur)
    for url in LISTES[1:]:
        assert api.get(url, {"emplacement": autre.pk}).json()["results"] == []


def test_livreur_refuse_en_ecriture_et_sur_les_mouvements(
    client_de: Any, livreur: User, article: Article
) -> None:
    api = client_de(livreur)
    for methode, url, corps in _ecritures(article):
        assert getattr(api, methode)(url, corps, format="json").status_code == 403, (methode, url)


def test_client_refuse_partout(client_de: Any, livreur: User, article: Article) -> None:
    api = client_de(ClientFactory())
    for url in LISTES:
        assert api.get(url).status_code == 403, url
    for methode, url, corps in _ecritures(article):
        assert getattr(api, methode)(url, corps, format="json").status_code == 403, (methode, url)


def test_anonyme_refuse_partout(api_client: APIClient, livreur: User, article: Article) -> None:
    for url in LISTES:
        assert api_client.get(url).status_code == 401, url
    for methode, url, corps in _ecritures(article):
        assert getattr(api_client, methode)(url, corps, format="json").status_code == 401


def test_les_lectures_sont_vides_pour_un_client_meme_sans_la_permission(
    livreur: User,
) -> None:
    """Seconde barrière : les sélecteurs filtrent même si une vue oubliait sa permission."""
    client = ClientFactory()
    assert Stock.objects.exists()
    for lecture in (emplacements_visibles, stocks_visibles, alertes_visibles):
        assert not lecture(client).exists()
