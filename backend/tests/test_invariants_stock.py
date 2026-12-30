"""Invariants du stock sur des suites aléatoires d'opérations (Hypothesis)."""

from __future__ import annotations

import contextlib
from typing import NamedTuple

import pytest
from django.db import transaction
from hypothesis import given, settings
from hypothesis import strategies as st

from apps.accounts.models import User
from apps.accounts.tests.factories import GestionnaireFactory
from apps.catalog.models import Article
from apps.catalog.tests.factories import EmballageFactory
from apps.core.errors import ErreurMetier
from apps.inventory.models import Alerte, Emplacement, MouvementStock, Stock, TypeMouvement
from apps.inventory.services import (
    corriger_mouvement,
    definir_seuil,
    enregistrer_mouvement,
    magasin,
)
from apps.inventory.tests.factories import emplacement_livreur

pytestmark = pytest.mark.django_db

T = TypeMouvement
_VERS_L_EXTERIEUR = {T.SORTIE, T.RESERVATION, T.LIBERATION, T.LIVRAISON}


class Operation(NamedTuple):
    type: str  # un type de mouvement, ou "SEUIL"
    lieu: int
    quantite: int


OPERATIONS = st.lists(
    st.builds(
        Operation,
        type=st.sampled_from([*T.values, "SEUIL"]),
        lieu=st.integers(0, 1),
        quantite=st.integers(1, 12),
    ),
    max_size=30,
)


def _executer(op: Operation, auteur: User, article: Article, lieux: list[Emplacement]) -> None:
    lieu, autre = lieux[op.lieu], lieux[1 - op.lieu]
    if op.type == "SEUIL":
        definir_seuil(auteur, lieu, article, op.quantite)
    elif op.type == T.CORRECTION:
        cible = MouvementStock.objects.order_by("-pk").first()
        if cible is not None:
            corriger_mouvement(auteur, cible, "Essai")
    else:
        type_mouvement = T(op.type)
        sort = type_mouvement in _VERS_L_EXTERIEUR
        enregistrer_mouvement(
            type_mouvement=type_mouvement,
            article=article,
            quantite=op.quantite,
            auteur=auteur,
            source=lieu if sort or type_mouvement == T.TRANSFERT else None,
            destination=(autre if type_mouvement == T.TRANSFERT else None if sort else lieu),
            motif="Essai",
        )


def _verifier(article: Article) -> None:
    for stock in Stock.objects.filter(article=article):
        assert 0 <= stock.reserve <= stock.quantite
        # L'historique seul redonne le solde, sans rupture d'un mouvement au suivant.
        courant = (0, 0)
        for m in MouvementStock.objects.filter(article=article).order_by("pk"):
            for cote in ("source", "destination"):
                if getattr(m, f"{cote}_id") == stock.emplacement_id:
                    avant, apres = (
                        (getattr(m, f"{cote}_quantite_{q}"), getattr(m, f"{cote}_reserve_{q}"))
                        for q in ("avant", "apres")
                    )
                    assert avant == courant
                    courant = apres
        assert courant == (stock.quantite, stock.reserve)
        actives = Alerte.objects.filter(stock=stock, resolue_le__isnull=True).count()
        assert actives == int(stock.seuil is not None and stock.libre < stock.seuil)


@settings(max_examples=40, deadline=None)
@given(operations=OPERATIONS)
def test_rg12_rg14_invariants(operations: list[Operation]) -> None:
    with transaction.atomic():
        auteur, article = GestionnaireFactory(), EmballageFactory()
        lieux = [magasin(), emplacement_livreur()]
        for op in operations:
            # Un refus est attendu ; l'état doit rester valide dans tous les cas.
            with contextlib.suppress(ErreurMetier):
                _executer(op, auteur, article, lieux)
            _verifier(article)
        transaction.set_rollback(True)
