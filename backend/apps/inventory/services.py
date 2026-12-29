"""Logique du stock. Seul module autorisé à écrire ``Stock.quantite`` et ``Stock.reserve``.

Chaque mouvement verrouille les soldes concernés (dans l'ordre des clés primaires,
pour éviter les interblocages), vérifie RG12, puis écrit les soldes et le mouvement
dans la même transaction.
"""

from __future__ import annotations

from typing import Any, NamedTuple

from django.db import transaction
from django.db.models import Q
from django.http import HttpRequest
from django.utils import timezone
from rest_framework import status
from rest_framework.exceptions import ValidationError
from rest_framework.request import Request

from apps.accounts.models import LivreurProfile, User
from apps.audit.models import ActionAudit
from apps.audit.services import journaliser
from apps.catalog.models import Article, TypeArticle
from apps.core.errors import CodeErreur, ErreurMetier, StockInsuffisant
from apps.inventory.models import (
    CHOIX_TYPES_MANUELS,
    Alerte,
    Emplacement,
    MouvementStock,
    Stock,
    TypeAlerte,
    TypeEmplacement,
    TypeMouvement,
)

Requete = Request | HttpRequest | None

QUANTITE_MAX_SOLDE = 2_147_483_647  # capacité d'un entier PostgreSQL


class _Effet(NamedTuple):
    """Sens de variation, à multiplier par la quantité du mouvement."""

    quantite: int
    reserve: int


_RETRAIT = _Effet(-1, 0)
_AJOUT = _Effet(+1, 0)

_EFFETS_SOURCE: dict[str, _Effet] = {
    TypeMouvement.SORTIE: _RETRAIT,
    TypeMouvement.TRANSFERT: _RETRAIT,
    TypeMouvement.AJUSTEMENT: _RETRAIT,
    TypeMouvement.CORRECTION: _RETRAIT,
    TypeMouvement.RESERVATION: _Effet(0, +1),
    TypeMouvement.LIBERATION: _Effet(0, -1),
    TypeMouvement.LIVRAISON: _Effet(-1, -1),
}
_EFFETS_DESTINATION: dict[str, _Effet] = {
    TypeMouvement.ENTREE: _AJOUT,
    TypeMouvement.TRANSFERT: _AJOUT,
    TypeMouvement.RECUPERATION_VIDES: _AJOUT,
    TypeMouvement.AJUSTEMENT: _AJOUT,
    TypeMouvement.CORRECTION: _AJOUT,
}


# Corriger à la main un mouvement né d'une commande désaccorderait le stock et la commande.
TYPES_MANUELS: frozenset[str] = frozenset(valeur for valeur, _ in CHOIX_TYPES_MANUELS)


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


def enregistrer_mouvement(
    *,
    type_mouvement: TypeMouvement,
    article: Article,
    quantite: int,
    auteur: User,
    source: Emplacement | None = None,
    destination: Emplacement | None = None,
    motif: str = "",
) -> MouvementStock:
    """Point d'entrée unique de toute variation de stock (RG12, RG14)."""
    motif = motif.strip()
    if type_mouvement == TypeMouvement.CORRECTION:
        raise ValidationError({"type": ["Une correction part du mouvement à corriger."]})
    if quantite <= 0:
        raise ValidationError({"quantite": ["La quantité doit être positive."]})
    _verifier_cotes(type_mouvement, source, destination)
    if type_mouvement == TypeMouvement.AJUSTEMENT and not motif:
        raise ValidationError({"motif": ["Le motif est obligatoire pour un ajustement."]})
    if type_mouvement == TypeMouvement.RECUPERATION_VIDES and article.type != TypeArticle.EMBALLAGE:
        raise ValidationError({"article": ["Seul un emballage consigné peut être récupéré."]})
    if type_mouvement == TypeMouvement.ENTREE and not article.actif:
        raise _interdite("Cet article est désactivé : il ne peut plus entrer en stock.")
    if destination is not None and _livreur_inactif(destination):
        raise _interdite("Ce livreur est désactivé : il ne peut plus recevoir de stock.")
    return _ecrire(
        type_mouvement=type_mouvement,
        article=article,
        quantite=quantite,
        auteur=auteur,
        source=source,
        destination=destination,
        motif=motif,
    )


def corriger_mouvement(auteur: User, mouvement: MouvementStock, motif: str) -> MouvementStock:
    """Annule l'effet d'un mouvement manuel par son inverse (RG13), une seule fois."""
    motif = motif.strip()
    if not motif:
        raise ValidationError({"motif": ["Le motif est obligatoire pour une correction."]})
    if mouvement.type == TypeMouvement.CORRECTION:
        raise _interdite("Une correction ne se corrige pas : saisissez un nouveau mouvement.")
    if mouvement.type not in TYPES_MANUELS:
        raise _interdite("Ce mouvement vient d'une commande : il ne se corrige pas à la main.")
    return _ecrire(
        type_mouvement=TypeMouvement.CORRECTION,
        article=mouvement.article,
        quantite=mouvement.quantite,
        auteur=auteur,
        source=mouvement.destination,
        destination=mouvement.source,
        motif=motif,
        corrige=mouvement,
    )


def _interdite(detail: str) -> ErreurMetier:
    return ErreurMetier(
        detail, code=CodeErreur.OPERATION_INTERDITE, status_http=status.HTTP_409_CONFLICT
    )


def _livreur_inactif(emplacement: Emplacement) -> bool:
    return emplacement.livreur is not None and not emplacement.livreur.user.is_active


def _verifier_cotes(
    type_mouvement: TypeMouvement, source: Emplacement | None, destination: Emplacement | None
) -> None:
    if type_mouvement == TypeMouvement.AJUSTEMENT:
        if (source is None) == (destination is None):
            raise ValidationError(
                {"source": ["Indiquez la source (manque) ou la destination (surplus)."]}
            )
        return
    erreurs: dict[str, list[str]] = {}
    for champ, lieu, effets in (
        ("source", source, _EFFETS_SOURCE),
        ("destination", destination, _EFFETS_DESTINATION),
    ):
        if type_mouvement in effets and lieu is None:
            erreurs[champ] = ["Obligatoire pour ce type de mouvement."]
        elif type_mouvement not in effets and lieu is not None:
            erreurs[champ] = ["Interdit pour ce type de mouvement."]
    if source is not None and source == destination:
        erreurs["destination"] = ["La destination doit être différente de la source."]
    if erreurs:
        raise ValidationError(erreurs)


def _verrouiller(article: Article, emplacements: list[Emplacement]) -> dict[int, Stock]:
    """Crée les soldes manquants puis les verrouille ; à appeler dans une transaction."""
    Stock.objects.bulk_create(
        [
            Stock(emplacement=lieu, article=article)
            for lieu in sorted(emplacements, key=lambda e: e.pk)
        ],
        ignore_conflicts=True,
    )
    stocks = (
        Stock.objects.select_for_update()
        .filter(article=article, emplacement__in=emplacements)
        .order_by("pk")
    )
    return {stock.emplacement_id: stock for stock in stocks}


def _ecrire(
    *,
    type_mouvement: TypeMouvement,
    article: Article,
    quantite: int,
    auteur: User,
    source: Emplacement | None,
    destination: Emplacement | None,
    motif: str,
    corrige: MouvementStock | None = None,
) -> MouvementStock:
    with transaction.atomic():
        stocks = _verrouiller(article, [lieu for lieu in (source, destination) if lieu])
        # Vérifié sous verrou : deux corrections simultanées ne passent pas toutes les deux.
        if corrige is not None and MouvementStock.objects.filter(corrige=corrige).exists():
            raise _interdite("Ce mouvement a déjà été corrigé.")
        soldes: dict[str, Any] = {}
        for cote, lieu, effets in (
            ("source", source, _EFFETS_SOURCE),
            ("destination", destination, _EFFETS_DESTINATION),
        ):
            if lieu is not None:
                stock = stocks[lieu.pk]
                soldes |= _appliquer(cote, stock, effets[type_mouvement], quantite)
        return MouvementStock.objects.create(
            article=article,
            type=type_mouvement,
            quantite=quantite,
            source=source,
            destination=destination,
            auteur=auteur,
            motif=motif,
            corrige=corrige,
            **soldes,
        )


def _appliquer(cote: str, stock: Stock, effet: _Effet, quantite: int) -> dict[str, int]:
    """Met à jour un solde verrouillé et renvoie ses valeurs avant et après (RG14)."""
    quantite_avant, reserve_avant = stock.quantite, stock.reserve
    quantite_apres = quantite_avant + effet.quantite * quantite
    reserve_apres = reserve_avant + effet.reserve * quantite
    if not 0 <= reserve_apres <= quantite_apres:
        raise StockInsuffisant(
            "Le stock ne couvre pas cette quantité.",
            extensions={
                "article": stock.article_id,
                "emplacement": stock.emplacement_id,
                "demande": quantite,
                "libre": stock.libre,
            },
        )
    if quantite_apres > QUANTITE_MAX_SOLDE:
        raise ValidationError({"quantite": ["Le stock dépasserait la quantité maximale."]})
    stock.quantite, stock.reserve = quantite_apres, reserve_apres
    stock.save(update_fields=["quantite", "reserve"])
    _evaluer_alerte(stock)
    return {
        f"{cote}_quantite_avant": quantite_avant,
        f"{cote}_quantite_apres": quantite_apres,
        f"{cote}_reserve_avant": reserve_avant,
        f"{cote}_reserve_apres": reserve_apres,
    }


def definir_seuil(
    auteur: User,
    emplacement: Emplacement,
    article: Article,
    seuil: int | None,
    requete: Requete = None,
) -> Stock:
    """Règle (ou retire, avec ``None``) le seuil d'alerte d'un article dans un emplacement."""
    with transaction.atomic():
        stock = _verrouiller(article, [emplacement])[emplacement.pk]
        avant = stock.seuil
        if avant != seuil:
            stock.seuil = seuil
            stock.save(update_fields=["seuil"])
            _evaluer_alerte(stock)
            journaliser(
                ActionAudit.SEUIL_MODIFIE,
                auteur=auteur,
                entite="Stock",
                entite_id=stock.pk,
                details={
                    "article": article.pk,
                    "emplacement": emplacement.pk,
                    "avant": avant,
                    "apres": seuil,
                },
                requete=requete,
            )
    return stock


def reevaluer_alertes(
    *, article: Article | None = None, livreur: LivreurProfile | None = None
) -> None:
    """À appeler quand un article ou un livreur est désactivé ou réactivé (Q24)."""
    stocks = Stock.objects.filter(seuil__isnull=False)
    if article is not None:
        stocks = stocks.filter(article_id=article.pk)
    if livreur is not None:
        stocks = stocks.filter(emplacement__livreur=livreur)
    with transaction.atomic():
        for stock in stocks.select_for_update(of=("self",)).order_by("pk"):
            _evaluer_alerte(stock)


def _reapprovisionnable(stock: Stock) -> bool:
    """Faux si l'article ou le livreur est désactivé ; relu en base, sous le verrou du solde."""
    return (
        Stock.objects.filter(pk=stock.pk, article__actif=True)
        .filter(
            Q(emplacement__livreur__isnull=True) | Q(emplacement__livreur__user__is_active=True)
        )
        .exists()
    )


def _evaluer_alerte(stock: Stock) -> None:
    """Ouvre ou résout l'alerte d'un solde verrouillé (RG16). Notifications : phase 6."""
    active = Alerte.objects.filter(
        stock=stock, type=TypeAlerte.STOCK_BAS, resolue_le__isnull=True
    ).first()
    seuil = stock.seuil
    if seuil is not None and stock.libre < seuil and _reapprovisionnable(stock):
        if active is None:
            Alerte.objects.create(
                stock=stock, libre_au_declenchement=stock.libre, seuil_au_declenchement=seuil
            )
    elif active is not None:
        active.resolue_le = timezone.now()
        active.save(update_fields=["resolue_le"])
