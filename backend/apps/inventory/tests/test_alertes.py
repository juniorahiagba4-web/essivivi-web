"""RG16 : alertes de stock bas, ouvertes et résolues automatiquement."""

from __future__ import annotations

import pytest

from apps.accounts.models import User
from apps.accounts.tests.factories import GestionnaireFactory
from apps.audit.models import JournalAudit
from apps.catalog.models import Article
from apps.catalog.tests.factories import ProduitFactory
from apps.inventory.models import Alerte, Emplacement, TypeMouvement
from apps.inventory.services import definir_seuil, enregistrer_mouvement, magasin
from apps.inventory.tests.factories import approvisionner, emplacement_livreur, solde

pytestmark = pytest.mark.django_db

T = TypeMouvement


@pytest.fixture
def auteur() -> User:
    return GestionnaireFactory()


@pytest.fixture
def article(auteur: User) -> Article:
    """10 unités au magasin, seuil 5."""
    produit = ProduitFactory(nom="Eau")
    approvisionner(produit, 10)
    definir_seuil(auteur, magasin(), produit, 5)
    return produit


def _sortir(auteur: User, article: Article, quantite: int, type_mouvement: T = T.SORTIE) -> None:
    enregistrer_mouvement(
        type_mouvement=type_mouvement,
        article=article,
        quantite=quantite,
        auteur=auteur,
        source=magasin(),
    )


def _actives(lieu: Emplacement | None = None) -> int:
    return Alerte.objects.filter(
        stock__emplacement=lieu or magasin(), resolue_le__isnull=True
    ).count()


def test_rg16_alerte_creee_sous_le_seuil(auteur: User, article: Article) -> None:
    _sortir(auteur, article, 5)
    assert _actives() == 0  # libre 5 = seuil : pas encore « sous » le seuil
    _sortir(auteur, article, 1)
    alerte = Alerte.objects.get()
    assert (alerte.type, alerte.resolue_le) == ("STOCK_BAS", None)
    assert (alerte.libre_au_declenchement, alerte.seuil_au_declenchement) == (4, 5)
    assert str(alerte) == "STOCK_BAS Eau @ Magasin"


def test_rg16_une_seule_alerte_active(auteur: User, article: Article) -> None:
    _sortir(auteur, article, 6)
    _sortir(auteur, article, 1)
    assert Alerte.objects.count() == 1


def test_rg16_resolue_quand_le_stock_remonte(auteur: User, article: Article) -> None:
    _sortir(auteur, article, 6)
    approvisionner(article, 1)
    assert Alerte.objects.get().resolue_le is not None
    _sortir(auteur, article, 1)
    assert (_actives(), Alerte.objects.count()) == (1, 2)


def test_rg16_une_reservation_declenche_l_alerte(auteur: User, article: Article) -> None:
    _sortir(auteur, article, 6, T.RESERVATION)
    assert _actives() == 1
    _sortir(auteur, article, 6, T.LIBERATION)
    assert _actives() == 0


def test_rg16_transfert_evalue_les_deux_emplacements(auteur: User, article: Article) -> None:
    livreur = emplacement_livreur()
    definir_seuil(auteur, livreur, article, 3)
    assert (_actives(), _actives(livreur)) == (0, 1)
    enregistrer_mouvement(
        type_mouvement=T.TRANSFERT,
        article=article,
        quantite=6,
        auteur=auteur,
        source=magasin(),
        destination=livreur,
    )
    assert (_actives(), _actives(livreur)) == (1, 0)


def test_rg16_changement_de_seuil_reevalue(auteur: User, article: Article) -> None:
    definir_seuil(auteur, magasin(), article, 11)
    assert _actives() == 1
    definir_seuil(auteur, magasin(), article, None)
    assert _actives() == 0


def test_rg16_seuil_sur_article_jamais_stocke(auteur: User) -> None:
    produit = ProduitFactory()
    stock = definir_seuil(auteur, magasin(), produit, 5)
    assert (stock.seuil, solde(produit), _actives()) == (5, (0, 0), 1)


def test_rg16_sans_seuil_pas_d_alerte(auteur: User) -> None:
    produit = ProduitFactory()
    approvisionner(produit, 1)
    _sortir(auteur, produit, 1)
    assert not Alerte.objects.exists()


def test_seuil_journalise(auteur: User, article: Article) -> None:
    entree = JournalAudit.objects.get(action="SEUIL_MODIFIE")
    assert entree.auteur == auteur
    assert entree.details == {
        "article": article.pk,
        "emplacement": magasin().pk,
        "avant": None,
        "apres": 5,
    }
    definir_seuil(auteur, magasin(), article, 5)  # inchangé : rien de journalisé
    assert JournalAudit.objects.filter(action="SEUIL_MODIFIE").count() == 1
