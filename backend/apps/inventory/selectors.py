"""Lectures du stock, filtrées selon l'utilisateur (anti-IDOR).

Le personnel voit tout, un livreur ne voit que son emplacement, les autres rien.
"""

from __future__ import annotations

from typing import Any

from django.db.models import QuerySet

from apps.accounts.models import Role
from apps.inventory.models import Alerte, Emplacement, MouvementStock, Stock


def _visibles[Q: QuerySet[Any]](qs: Q, user: Any, chemin_livreur: str) -> Q:
    if getattr(user, "est_staff", False):
        return qs
    if getattr(user, "role", None) == Role.LIVREUR:
        return qs.filter(**{chemin_livreur: user})
    return qs.none()


def emplacements_visibles(user: Any) -> QuerySet[Emplacement]:
    return _visibles(Emplacement.objects.all(), user, "livreur__user")


def stocks_visibles(user: Any) -> QuerySet[Stock]:
    qs = Stock.objects.select_related("article", "emplacement")
    return _visibles(qs, user, "emplacement__livreur__user")


def alertes_visibles(user: Any) -> QuerySet[Alerte]:
    qs = Alerte.objects.select_related("stock__article", "stock__emplacement")
    return _visibles(qs, user, "stock__emplacement__livreur__user")


def mouvements() -> QuerySet[MouvementStock]:
    """Historique complet, réservé au personnel (permission de la vue)."""
    return MouvementStock.objects.select_related(
        "article", "source", "destination", "auteur", "correction"
    )
