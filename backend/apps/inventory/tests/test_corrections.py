"""RG13 : une erreur se corrige par un mouvement inverse, motivé, une seule fois."""

from __future__ import annotations

from typing import Any

import pytest
from rest_framework.exceptions import ValidationError

from apps.accounts.models import User
from apps.accounts.tests.factories import GestionnaireFactory
from apps.catalog.tests.factories import EmballageFactory, ProduitFactory
from apps.core.errors import CodeErreur, ErreurMetier, StockInsuffisant
from apps.inventory.models import MouvementStock, TypeMouvement
from apps.inventory.services import corriger_mouvement, enregistrer_mouvement, magasin
from apps.inventory.tests.factories import approvisionner, emplacement_livreur, solde

pytestmark = pytest.mark.django_db

T = TypeMouvement


@pytest.fixture
def auteur() -> User:
    return GestionnaireFactory()


@pytest.mark.parametrize(
    ("type_mouvement", "source", "destination"),
    [
        (T.ENTREE, None, "magasin"),
        (T.SORTIE, "magasin", None),
        (T.TRANSFERT, "magasin", "livreur"),
        (T.AJUSTEMENT, "magasin", None),
        (T.AJUSTEMENT, None, "magasin"),
    ],
)
def test_rg13_correction_retablit_les_soldes(
    auteur: User, type_mouvement: T, source: str | None, destination: str | None
) -> None:
    article = ProduitFactory()
    lieux = {"magasin": magasin(), "livreur": emplacement_livreur()}
    approvisionner(article, 10)
    approvisionner(article, 2, lieux["livreur"])
    original = enregistrer_mouvement(
        type_mouvement=type_mouvement,
        article=article,
        quantite=3,
        auteur=auteur,
        source=lieux[source] if source else None,
        destination=lieux[destination] if destination else None,
        motif="Saisie",
    )

    correction = corriger_mouvement(auteur, original, " Erreur de saisie ")

    assert (solde(article), solde(article, lieux["livreur"])) == ((10, 0), (2, 0))
    assert correction.type == T.CORRECTION
    assert (correction.source, correction.destination) == (original.destination, original.source)
    assert (correction.corrige, correction.quantite) == (original, 3)
    assert correction.motif == "Erreur de saisie"
    relu = MouvementStock.objects.get(pk=original.pk)
    assert (relu.type, relu.quantite, relu.motif) == (type_mouvement, 3, "Saisie")


def test_rg13_correction_sans_motif_refusee(auteur: User) -> None:
    approvisionner(ProduitFactory(), 5)
    with pytest.raises(ValidationError):
        corriger_mouvement(auteur, MouvementStock.objects.get(), "  ")


def test_rg13_double_correction_refusee(auteur: User) -> None:
    article = ProduitFactory()
    approvisionner(article, 5)
    entree = MouvementStock.objects.get()
    approvisionner(article, 5)
    corriger_mouvement(auteur, entree, "Erreur")
    with pytest.raises(ErreurMetier) as erreur:
        corriger_mouvement(auteur, entree, "Encore")
    assert erreur.value.code == CodeErreur.OPERATION_INTERDITE
    assert solde(article) == (5, 0)


def test_rg13_correction_d_une_correction_refusee(auteur: User) -> None:
    approvisionner(ProduitFactory(), 5)
    correction = corriger_mouvement(auteur, MouvementStock.objects.get(), "Erreur")
    with pytest.raises(ErreurMetier) as erreur:
        corriger_mouvement(auteur, correction, "Encore")
    assert erreur.value.code == CodeErreur.OPERATION_INTERDITE


def test_rg12_correction_rendant_le_stock_negatif_refusee(auteur: User) -> None:
    article = ProduitFactory()
    approvisionner(article, 10)
    entree = MouvementStock.objects.get()
    enregistrer_mouvement(
        type_mouvement=T.SORTIE, article=article, quantite=8, auteur=auteur, source=magasin()
    )
    with pytest.raises(StockInsuffisant):
        corriger_mouvement(auteur, entree, "Erreur")
    assert solde(article) == (2, 0)


@pytest.mark.parametrize(
    ("type_mouvement", "cote"),
    [
        (T.RESERVATION, "source"),
        (T.LIBERATION, "source"),
        (T.LIVRAISON, "source"),
        (T.RECUPERATION_VIDES, "destination"),
    ],
)
def test_mouvement_de_commande_non_corrigeable(auteur: User, type_mouvement: T, cote: str) -> None:
    article = EmballageFactory()
    approvisionner(article, 10)
    enregistrer_mouvement(
        type_mouvement=T.RESERVATION, article=article, quantite=5, auteur=auteur, source=magasin()
    )
    cotes: dict[str, Any] = {cote: magasin()}
    mouvement = enregistrer_mouvement(
        type_mouvement=type_mouvement, article=article, quantite=2, auteur=auteur, **cotes
    )
    with pytest.raises(ErreurMetier) as erreur:
        corriger_mouvement(auteur, mouvement, "Erreur")
    assert erreur.value.code == CodeErreur.OPERATION_INTERDITE


def test_correction_possible_apres_desactivation(auteur: User) -> None:
    """Une erreur de saisie reste corrigeable quand l'article et le livreur sont désactivés."""
    article, livreur = ProduitFactory(), emplacement_livreur()
    approvisionner(article, 5, livreur)
    transfert = enregistrer_mouvement(
        type_mouvement=T.TRANSFERT,
        article=article,
        quantite=5,
        auteur=auteur,
        source=livreur,
        destination=magasin(),
    )
    article.actif = False
    article.save()
    assert livreur.livreur is not None
    User.objects.filter(pk=livreur.livreur.user_id).update(is_active=False)
    corriger_mouvement(auteur, MouvementStock.objects.get(pk=transfert.pk), "Erreur")
    assert solde(article, livreur) == (5, 0)
