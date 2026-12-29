"""Fabriques d'articles pour les tests."""

from __future__ import annotations

from typing import Any, cast

import factory

from apps.catalog.models import Emballage, Produit


class _EmballageFactory(factory.django.DjangoModelFactory[Emballage]):
    class Meta:
        model = Emballage

    nom = factory.Sequence(lambda n: f"Casier {n}")
    montant_consigne = 2500


class _ProduitFactory(factory.django.DjangoModelFactory[Produit]):
    class Meta:
        model = Produit

    nom = factory.Sequence(lambda n: f"Boisson {n}")
    prix = 6000


def EmballageFactory(**kwargs: Any) -> Emballage:  # noqa: N802
    return cast("Emballage", _EmballageFactory(**kwargs))


def ProduitFactory(**kwargs: Any) -> Produit:  # noqa: N802
    return cast("Produit", _ProduitFactory(**kwargs))
