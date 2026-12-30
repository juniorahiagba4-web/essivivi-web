"""Concurrence réelle sur le stock : plusieurs connexions PostgreSQL simultanées."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from typing import Any

import pytest
from django.db import connection

from apps.accounts.tests.factories import GestionnaireFactory
from apps.catalog.services import modifier_produit
from apps.catalog.tests.factories import ProduitFactory
from apps.core.errors import ErreurMetier, StockInsuffisant
from apps.inventory.models import Alerte, MouvementStock, Stock, TypeMouvement
from apps.inventory.services import (
    corriger_mouvement,
    definir_seuil,
    enregistrer_mouvement,
    magasin,
)
from apps.inventory.tests.factories import approvisionner, emplacement_livreur, solde

pytestmark = [pytest.mark.django_db(transaction=True), pytest.mark.concurrency]

T = TypeMouvement


def _en_parallele(actions: Sequence[Callable[[], object]]) -> list[Exception | None]:
    """Lance les actions au même instant ; renvoie l'erreur de chacune, ou ``None``."""
    depart = Barrier(len(actions))

    def executer(action: Callable[[], object]) -> Exception | None:
        try:
            connection.ensure_connection()
            depart.wait(timeout=20)
            action()
        except Exception as exc:  # noqa: BLE001 - l'erreur est vérifiée par le test
            return exc
        finally:
            connection.close()
        return None

    with ThreadPoolExecutor(max_workers=len(actions)) as pool:
        return list(pool.map(executer, actions))


def test_rg12_sorties_concurrentes() -> None:
    article, auteur, lieu = ProduitFactory(), GestionnaireFactory(), magasin()
    approvisionner(article, 10)

    def sortir() -> None:
        enregistrer_mouvement(
            type_mouvement=T.SORTIE, article=article, quantite=3, auteur=auteur, source=lieu
        )

    resultats = _en_parallele([sortir] * 8)

    assert resultats.count(None) == 3
    assert sum(isinstance(r, StockInsuffisant) for r in resultats) == 5
    assert solde(article) == (1, 0)


def test_transferts_croises_sans_interblocage() -> None:
    article, auteur = ProduitFactory(), GestionnaireFactory()
    a, b = magasin(), emplacement_livreur()
    approvisionner(article, 50, a)
    approvisionner(article, 50, b)

    def transferer(sens: bool) -> Callable[[], None]:
        def action() -> None:
            for _ in range(10):
                enregistrer_mouvement(
                    type_mouvement=T.TRANSFERT,
                    article=article,
                    quantite=1,
                    auteur=auteur,
                    source=a if sens else b,
                    destination=b if sens else a,
                )

        return action

    assert _en_parallele([transferer(i % 2 == 0) for i in range(4)]) == [None] * 4
    assert (solde(article, a), solde(article, b)) == ((50, 0), (50, 0))


def test_premiere_entree_concurrente() -> None:
    article, auteur, lieu = ProduitFactory(), GestionnaireFactory(), magasin()

    def entrer() -> None:
        enregistrer_mouvement(
            type_mouvement=T.ENTREE, article=article, quantite=1, auteur=auteur, destination=lieu
        )

    assert _en_parallele([entrer] * 5) == [None] * 5
    assert Stock.objects.get(article=article).quantite == 5


def test_rg13_double_correction_concurrente() -> None:
    article, auteur = ProduitFactory(), GestionnaireFactory()
    approvisionner(article, 5)
    entree = MouvementStock.objects.get()
    approvisionner(article, 5)

    resultats = _en_parallele([lambda: corriger_mouvement(auteur, entree, "Erreur")] * 2)

    assert resultats.count(None) == 1
    assert sum(isinstance(r, ErreurMetier) for r in resultats) == 1
    assert solde(article) == (5, 0)


def test_rg16_une_seule_alerte_en_concurrence() -> None:
    article, auteur, lieu = ProduitFactory(), GestionnaireFactory(), magasin()
    approvisionner(article, 10)
    definir_seuil(auteur, lieu, article, 10)

    def sortir() -> None:
        enregistrer_mouvement(
            type_mouvement=T.SORTIE, article=article, quantite=1, auteur=auteur, source=lieu
        )

    assert _en_parallele([sortir] * 5) == [None] * 5
    assert Alerte.objects.count() == 1


def test_double_envoi_simultane_ne_cree_qu_un_mouvement(client_de: Any) -> None:
    article, auteur, lieu = ProduitFactory(), GestionnaireFactory(), magasin()
    corps = {"type": "ENTREE", "article": article.pk, "quantite": 5, "destination": lieu.pk}
    clients = [client_de(auteur) for _ in range(4)]
    reponses: list[Any] = []

    def envoyer(api: Any) -> Callable[[], None]:
        return lambda: reponses.append(
            api.post(
                "/api/v1/stock-movements/", corps, format="json", HTTP_IDEMPOTENCY_KEY="saisie-1"
            )
        )

    assert _en_parallele([envoyer(api) for api in clients]) == [None] * 4
    assert [r.status_code for r in reponses] == [201] * 4
    assert len({r.json()["id"] for r in reponses}) == 1
    assert solde(article) == (5, 0)


def test_desactivation_d_article_et_mouvements_sans_interblocage() -> None:
    """Modifier un article ne bloque pas les mouvements qui le référencent (clé étrangère)."""
    article, auteur, lieu = ProduitFactory(), GestionnaireFactory(), magasin()
    approvisionner(article, 100)
    definir_seuil(auteur, lieu, article, 100)

    def sortir() -> None:
        for _ in range(15):
            enregistrer_mouvement(
                type_mouvement=T.SORTIE, article=article, quantite=1, auteur=auteur, source=lieu
            )

    def basculer() -> None:
        for i in range(15):
            modifier_produit(auteur, article, {"actif": i % 2 == 1})

    assert _en_parallele([sortir, sortir, basculer]) == [None] * 3
    assert solde(article) == (70, 0)
    assert not Alerte.objects.filter(resolue_le__isnull=True).exists()  # finit désactivé
