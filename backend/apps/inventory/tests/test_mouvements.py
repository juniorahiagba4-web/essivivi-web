"""Service unique de mouvement : effets (RG14), jamais de stock négatif (RG12)."""

from __future__ import annotations

from typing import Any

import pytest
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from apps.accounts.models import User
from apps.accounts.tests.factories import GestionnaireFactory
from apps.catalog.models import Article
from apps.catalog.tests.factories import EmballageFactory, ProduitFactory
from apps.core.errors import CodeErreur, ErreurMetier, StockInsuffisant
from apps.inventory.models import MouvementStock, Stock, TypeMouvement
from apps.inventory.services import enregistrer_mouvement, magasin
from apps.inventory.tests.factories import approvisionner, emplacement_livreur, solde

pytestmark = pytest.mark.django_db

T = TypeMouvement


@pytest.fixture
def auteur() -> User:
    return GestionnaireFactory()


@pytest.fixture
def article(auteur: User) -> Article:
    """Emballage (accepté par tous les types) : quantité 10, réservé 4 au magasin."""
    emballage = EmballageFactory()
    approvisionner(emballage, 10)
    enregistrer_mouvement(
        type_mouvement=T.RESERVATION,
        article=emballage,
        quantite=4,
        auteur=auteur,
        source=magasin(),
    )
    return emballage


@pytest.mark.parametrize(
    ("type_mouvement", "cote", "attendu"),
    [
        (T.SORTIE, "source", (7, 4)),
        (T.RESERVATION, "source", (10, 7)),
        (T.LIBERATION, "source", (10, 1)),
        (T.LIVRAISON, "source", (7, 1)),
        (T.AJUSTEMENT, "source", (7, 4)),
        (T.ENTREE, "destination", (13, 4)),
        (T.RECUPERATION_VIDES, "destination", (13, 4)),
        (T.AJUSTEMENT, "destination", (13, 4)),
    ],
)
def test_rg14_effet_de_chaque_type(
    auteur: User, article: Article, type_mouvement: T, cote: str, attendu: tuple[int, int]
) -> None:
    cotes: dict[str, Any] = {cote: magasin()}
    enregistrer_mouvement(
        type_mouvement=type_mouvement,
        article=article,
        quantite=3,
        auteur=auteur,
        motif="Inventaire",
        **cotes,
    )
    assert solde(article) == attendu


def test_rg14_avant_apres_auteur_et_heure_enregistres(auteur: User, article: Article) -> None:
    livreur = emplacement_livreur()
    debut = timezone.now()
    mouvement = enregistrer_mouvement(
        type_mouvement=T.TRANSFERT,
        article=article,
        quantite=3,
        auteur=auteur,
        source=magasin(),
        destination=livreur,
        motif="  Chargement  ",
    )
    m = MouvementStock.objects.get(pk=mouvement.pk)
    assert (m.source_quantite_avant, m.source_quantite_apres) == (10, 7)
    assert (m.source_reserve_avant, m.source_reserve_apres) == (4, 4)
    assert (m.destination_quantite_avant, m.destination_quantite_apres) == (0, 3)
    assert (m.destination_reserve_avant, m.destination_reserve_apres) == (0, 0)
    assert (m.auteur, m.quantite, m.motif) == (auteur, 3, "Chargement")
    assert debut <= m.horodatage <= timezone.now()
    assert (solde(article), solde(article, livreur)) == ((7, 4), (3, 0))


@pytest.mark.parametrize(
    ("type_mouvement", "quantite"),
    [(T.SORTIE, 7), (T.AJUSTEMENT, 7), (T.LIVRAISON, 5), (T.LIBERATION, 5), (T.SORTIE, 11)],
)
def test_rg12_mouvement_non_couvert_refuse(
    auteur: User, article: Article, type_mouvement: T, quantite: int
) -> None:
    avant = MouvementStock.objects.count()
    with pytest.raises(StockInsuffisant) as erreur:
        enregistrer_mouvement(
            type_mouvement=type_mouvement,
            article=article,
            quantite=quantite,
            auteur=auteur,
            source=magasin(),
            motif="Essai",
        )
    assert erreur.value.extensions == {
        "article": article.pk,
        "emplacement": magasin().pk,
        "demande": quantite,
        "libre": 6,
    }
    assert solde(article) == (10, 4)
    assert MouvementStock.objects.count() == avant


def test_rg05_reservation_au_dela_du_libre_refusee(auteur: User, article: Article) -> None:
    with pytest.raises(StockInsuffisant):
        enregistrer_mouvement(
            type_mouvement=T.RESERVATION,
            article=article,
            quantite=7,
            auteur=auteur,
            source=magasin(),
        )
    assert solde(article) == (10, 4)


@pytest.mark.parametrize(
    ("type_mouvement", "source", "destination"),
    [
        (T.ENTREE, "magasin", None),
        (T.ENTREE, "magasin", "livreur"),
        (T.SORTIE, None, None),
        (T.SORTIE, "magasin", "livreur"),
        (T.RESERVATION, None, "magasin"),
        (T.TRANSFERT, "magasin", None),
        (T.TRANSFERT, "magasin", "magasin"),
        (T.AJUSTEMENT, "magasin", "livreur"),
        (T.AJUSTEMENT, None, None),
    ],
)
def test_combinaison_source_destination_invalide(
    auteur: User, article: Article, type_mouvement: T, source: str | None, destination: str | None
) -> None:
    lieux = {"magasin": magasin(), "livreur": emplacement_livreur()}
    with pytest.raises(ValidationError):
        enregistrer_mouvement(
            type_mouvement=type_mouvement,
            article=article,
            quantite=1,
            auteur=auteur,
            source=lieux[source] if source else None,
            destination=lieux[destination] if destination else None,
            motif="Essai",
        )


@pytest.mark.parametrize("quantite", [0, -3])
def test_quantite_nulle_ou_negative_refusee(auteur: User, article: Article, quantite: int) -> None:
    with pytest.raises(ValidationError):
        enregistrer_mouvement(
            type_mouvement=T.ENTREE,
            article=article,
            quantite=quantite,
            auteur=auteur,
            destination=magasin(),
        )


@pytest.mark.parametrize("motif", ["", "   "])
def test_ajustement_sans_motif_refuse(auteur: User, article: Article, motif: str) -> None:
    with pytest.raises(ValidationError):
        enregistrer_mouvement(
            type_mouvement=T.AJUSTEMENT,
            article=article,
            quantite=1,
            auteur=auteur,
            source=magasin(),
            motif=motif,
        )


def test_vides_reserves_aux_emballages(auteur: User) -> None:
    with pytest.raises(ValidationError):
        enregistrer_mouvement(
            type_mouvement=T.RECUPERATION_VIDES,
            article=ProduitFactory(),
            quantite=1,
            auteur=auteur,
            destination=magasin(),
        )


def test_correction_refusee_hors_corriger_mouvement(auteur: User, article: Article) -> None:
    with pytest.raises(ValidationError):
        enregistrer_mouvement(
            type_mouvement=T.CORRECTION,
            article=article,
            quantite=1,
            auteur=auteur,
            source=magasin(),
            motif="Essai",
        )


def test_livreur_desactive_ne_recoit_plus_de_stock(auteur: User) -> None:
    article = ProduitFactory()
    livreur = emplacement_livreur()
    approvisionner(article, 5, livreur)
    assert livreur.livreur is not None
    User.objects.filter(pk=livreur.livreur.user_id).update(is_active=False)
    livreur.refresh_from_db()

    with pytest.raises(ErreurMetier) as erreur:
        approvisionner(article, 1, livreur)
    assert erreur.value.code == CodeErreur.OPERATION_INTERDITE
    assert erreur.value.status_http == 409

    enregistrer_mouvement(
        type_mouvement=T.TRANSFERT,
        article=article,
        quantite=5,
        auteur=auteur,
        source=livreur,
        destination=magasin(),
    )
    assert (solde(article), solde(article, livreur)) == ((5, 0), (0, 0))


def test_article_desactive_n_entre_plus(auteur: User) -> None:
    article = ProduitFactory()
    approvisionner(article, 5)
    article.actif = False
    article.save()
    with pytest.raises(ErreurMetier) as erreur:
        approvisionner(article, 1)
    assert erreur.value.code == CodeErreur.OPERATION_INTERDITE
    enregistrer_mouvement(
        type_mouvement=T.SORTIE, article=article, quantite=5, auteur=auteur, source=magasin()
    )
    assert Stock.objects.get(article=article).quantite == 0


def test_solde_au_dela_de_la_capacite_refuse(auteur: User) -> None:
    article = ProduitFactory()
    approvisionner(article, 1)
    Stock.objects.filter(article=article).update(quantite=2_147_483_647)
    with pytest.raises(ValidationError):
        approvisionner(article, 1)
    assert solde(article) == (2_147_483_647, 0)
