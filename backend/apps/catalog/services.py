"""Création et modification du catalogue (gestionnaires), journalisées dans l'audit."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from django.db import IntegrityError, transaction
from django.http import HttpRequest
from rest_framework.exceptions import ValidationError
from rest_framework.request import Request

from apps.accounts.models import User
from apps.audit.models import ActionAudit
from apps.audit.services import journaliser
from apps.catalog.models import Emballage, Produit
from apps.inventory.services import reevaluer_alertes

Requete = Request | HttpRequest | None


def creer_produit(auteur: User, donnees: Mapping[str, Any], requete: Requete = None) -> Produit:
    produit = Produit(**donnees)
    _verifier_consigne(produit)
    _enregistrer(auteur, produit, ActionAudit.ARTICLE_CREE, {"type": "PRODUIT"}, requete)
    return produit


def creer_emballage(auteur: User, donnees: Mapping[str, Any], requete: Requete = None) -> Emballage:
    emballage = Emballage(**donnees)
    _enregistrer(auteur, emballage, ActionAudit.ARTICLE_CREE, {"type": "EMBALLAGE"}, requete)
    return emballage


def modifier_produit(
    auteur: User, produit: Produit, donnees: Mapping[str, Any], requete: Requete = None
) -> Produit:
    with transaction.atomic():
        # Relu sous verrou : une modification simultanée n'est jamais écrasée. ``no_key`` laisse
        # passer les mouvements de stock, dont la clé étrangère pointe vers l'article.
        actuel = Produit.objects.select_for_update(no_key=True).get(pk=produit.pk)
        champs = _appliquer(actuel, donnees)
        _verifier_consigne(actuel)
        if champs:
            _enregistrer(auteur, actuel, ActionAudit.ARTICLE_MODIFIE, {"champs": champs}, requete)
        if "actif" in champs:
            reevaluer_alertes(article=actuel)
    return actuel


def modifier_emballage(
    auteur: User, emballage: Emballage, donnees: Mapping[str, Any], requete: Requete = None
) -> Emballage:
    with transaction.atomic():
        actuel = Emballage.objects.select_for_update(no_key=True).get(pk=emballage.pk)
        champs = _appliquer(actuel, donnees)
        if champs:
            _enregistrer(auteur, actuel, ActionAudit.ARTICLE_MODIFIE, {"champs": champs}, requete)
        if "actif" in champs:
            reevaluer_alertes(article=actuel)
    return actuel


def _appliquer(article: Produit | Emballage, donnees: Mapping[str, Any]) -> list[str]:
    """Affecte les valeurs et renvoie les champs réellement changés."""
    champs = sorted(nom for nom, valeur in donnees.items() if getattr(article, nom) != valeur)
    for nom in champs:
        setattr(article, nom, donnees[nom])
    return champs


def _verifier_consigne(produit: Produit) -> None:
    if (produit.emballage is None) != (produit.emballages_par_unite is None):
        raise ValidationError(
            {"emballage": ["Indiquez l'emballage et le nombre d'emballages par unité, ou aucun."]}
        )


def _enregistrer(
    auteur: User,
    article: Produit | Emballage,
    action: ActionAudit,
    details: dict[str, Any],
    requete: Requete,
) -> None:
    try:
        with transaction.atomic():
            article.save()
            journaliser(
                action,
                auteur=auteur,
                entite="Article",
                entite_id=article.pk,
                details=details,
                requete=requete,
            )
    except IntegrityError as exc:
        if "article_nom_unique" not in str(exc):
            raise
        raise ValidationError({"nom": ["Un article de ce type porte déjà ce nom."]}) from exc
