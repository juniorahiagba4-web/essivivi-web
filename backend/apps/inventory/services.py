"""Logique du stock. Seul module autorisé à écrire ``Stock.quantite`` et ``Stock.reserve``."""

from __future__ import annotations

from apps.accounts.models import LivreurProfile
from apps.inventory.models import Emplacement, TypeEmplacement


def magasin() -> Emplacement:
    """Le magasin unique, créé par migration (recréé si absent, par exemple après le
    vidage d'une base de test transactionnelle)."""
    emplacement, _ = Emplacement.objects.get_or_create(
        type=TypeEmplacement.MAGASIN, defaults={"nom": "Magasin"}
    )
    return emplacement


def emplacement_de(livreur: LivreurProfile) -> Emplacement:
    emplacement, _ = Emplacement.objects.get_or_create(
        livreur=livreur,
        defaults={"type": TypeEmplacement.LIVREUR, "nom": f"Livreur {livreur.matricule}"},
    )
    return emplacement
