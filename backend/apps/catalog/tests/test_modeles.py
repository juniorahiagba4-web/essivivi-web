"""Contraintes de la base sur le catalogue."""

from __future__ import annotations

from typing import Any

import pytest
from django.db import IntegrityError, transaction

from apps.catalog.models import TypeArticle
from apps.catalog.tests.factories import EmballageFactory, ProduitFactory

pytestmark = pytest.mark.django_db


def test_le_type_est_fixe_par_la_sous_classe() -> None:
    assert ProduitFactory().type == TypeArticle.PRODUIT
    assert EmballageFactory().type == TypeArticle.EMBALLAGE
    assert str(ProduitFactory(nom="Eau 1 L")) == "Eau 1 L"


def test_prix_nul_refuse() -> None:
    with pytest.raises(IntegrityError, match="produit_prix_positif"), transaction.atomic():
        ProduitFactory(prix=0)


@pytest.mark.parametrize("cas", ["sans_nombre", "sans_emballage", "nombre_nul"])
def test_consigne_incomplete_refusee(cas: str) -> None:
    emballage = EmballageFactory()
    cas_possibles: dict[str, dict[str, Any]] = {
        "sans_nombre": {"emballage": emballage},
        "sans_emballage": {"emballages_par_unite": 1},
        "nombre_nul": {"emballage": emballage, "emballages_par_unite": 0},
    }
    with pytest.raises(IntegrityError, match="produit_consigne_complete"), transaction.atomic():
        ProduitFactory(**cas_possibles[cas])


def test_nom_unique_par_type_sans_tenir_compte_de_la_casse() -> None:
    ProduitFactory(nom="Eau 1 L")
    EmballageFactory(nom="Eau 1 L")  # autre type : accepté
    with pytest.raises(IntegrityError, match="article_nom_unique"), transaction.atomic():
        ProduitFactory(nom="eau 1 l")
