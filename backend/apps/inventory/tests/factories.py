"""Aides de test du stock : tout passe par le service, jamais par ``Stock`` directement."""

from __future__ import annotations

from typing import Any

from apps.accounts.tests.factories import GestionnaireFactory, LivreurFactory
from apps.catalog.models import Article
from apps.inventory.models import Emplacement, Stock, TypeMouvement
from apps.inventory.services import emplacement_de, enregistrer_mouvement, magasin


def approvisionner(
    article: Article, quantite: int, emplacement: Emplacement | None = None
) -> Stock:
    lieu = emplacement or magasin()
    enregistrer_mouvement(
        type_mouvement=TypeMouvement.ENTREE,
        article=article,
        quantite=quantite,
        auteur=GestionnaireFactory(),
        destination=lieu,
    )
    return Stock.objects.get(emplacement=lieu, article=article)


def emplacement_livreur(**kwargs: Any) -> Emplacement:
    return emplacement_de(LivreurFactory(**kwargs).profil_livreur)


def solde(article: Article, emplacement: Emplacement | None = None) -> tuple[int, int]:
    """(quantité, réservé) lus en base."""
    stock = Stock.objects.filter(emplacement=emplacement or magasin(), article=article).first()
    return (stock.quantite, stock.reserve) if stock else (0, 0)
