"""RG16 : alertes de stock bas, ouvertes et résolues automatiquement."""

from __future__ import annotations

import pytest

from apps.accounts.models import User
from apps.accounts.services import desactiver_compte, reactiver_compte
from apps.accounts.tests.factories import AdminFactory, GestionnaireFactory
from apps.audit.models import JournalAudit
from apps.catalog.models import Article
from apps.catalog.services import modifier_emballage, modifier_produit
from apps.catalog.tests.factories import EmballageFactory, ProduitFactory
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


# --- Article ou livreur désactivé : aucune alerte (Q24) ------------------------------------


def test_rg16_article_desactive_n_alerte_plus(auteur: User) -> None:
    produit = ProduitFactory()
    approvisionner(produit, 10)
    definir_seuil(auteur, magasin(), produit, 5)
    _sortir(auteur, produit, 6)
    assert _actives() == 1
    modifier_produit(auteur, produit, {"actif": False})
    assert _actives() == 0
    _sortir(auteur, produit, 1)  # on écoule le reste : toujours pas d'alerte
    assert _actives() == 0
    modifier_produit(auteur, produit, {"actif": True})
    assert _actives() == 1


def test_rg16_emballage_desactive_n_alerte_plus(auteur: User) -> None:
    emballage = EmballageFactory()
    definir_seuil(auteur, magasin(), emballage, 5)
    assert _actives() == 1
    modifier_emballage(auteur, emballage, {"actif": False})
    assert _actives() == 0


def test_rg16_livreur_desactive_n_alerte_plus(article: Article) -> None:
    admin, livreur = AdminFactory(), emplacement_livreur()
    assert livreur.livreur is not None
    compte = livreur.livreur.user
    approvisionner(article, 4, livreur)
    definir_seuil(admin, livreur, article, 3)
    definir_seuil(admin, magasin(), article, 20)

    desactiver_compte(admin, compte)
    enregistrer_mouvement(
        type_mouvement=T.TRANSFERT,
        article=article,
        quantite=4,
        auteur=admin,
        source=livreur,
        destination=magasin(),
    )
    assert (_actives(livreur), _actives()) == (0, 1)  # l'alerte du magasin n'est pas touchée

    reactiver_compte(admin, compte)
    assert _actives(livreur) == 1
    desactiver_compte(admin, compte)
    assert _actives(livreur) == 0


def test_rg16_seuil_regle_sur_un_article_desactive(auteur: User) -> None:
    definir_seuil(auteur, magasin(), ProduitFactory(actif=False), 5)
    assert _actives() == 0
