"""Journal d'audit en ajout seul.

L'immuabilité est garantie à trois niveaux : le modèle (``save``/``delete``),
le queryset (``update``/``delete``) et la base (trigger PostgreSQL, migration
``0002``). L'admin Django est en lecture seule.
"""

from __future__ import annotations

from enum import StrEnum
from typing import Any

from django.conf import settings
from django.core.serializers.json import DjangoJSONEncoder
from django.db import models
from django.utils import timezone


class ActionAudit(StrEnum):
    """Actions journalisées. Valeurs stables (filtrées par le front et l'API)."""

    # Authentification
    CONNEXION = "CONNEXION"
    CONNEXION_ECHEC = "CONNEXION_ECHEC"
    COMPTE_VERROUILLE = "COMPTE_VERROUILLE"
    DECONNEXION = "DECONNEXION"
    JETON_REUTILISE = "JETON_REUTILISE"
    # Cycle de vie des comptes
    INSCRIPTION = "INSCRIPTION"
    EMAIL_VERIFIE = "EMAIL_VERIFIE"
    COMPTE_CREE = "COMPTE_CREE"
    COMPTE_ACTIVE = "COMPTE_ACTIVE"
    COMPTE_DESACTIVE = "COMPTE_DESACTIVE"
    COMPTE_REACTIVE = "COMPTE_REACTIVE"
    COMPTE_DEVERROUILLE = "COMPTE_DEVERROUILLE"
    ROLE_CHANGE = "ROLE_CHANGE"
    PROFIL_MODIFIE = "PROFIL_MODIFIE"
    # Mots de passe
    MDP_REINITIALISATION_DEMANDEE = "MDP_REINITIALISATION_DEMANDEE"
    MDP_REINITIALISE = "MDP_REINITIALISE"
    MDP_CHANGE = "MDP_CHANGE"
    # Double authentification
    DEUX_FACTEURS_ACTIVE = "DEUX_FACTEURS_ACTIVE"
    DEUX_FACTEURS_DESACTIVE = "DEUX_FACTEURS_DESACTIVE"
    DEUX_FACTEURS_REINITIALISE = "DEUX_FACTEURS_REINITIALISE"
    CODES_SECOURS_REGENERES = "CODES_SECOURS_REGENERES"
    CODE_SECOURS_UTILISE = "CODE_SECOURS_UTILISE"
    # Catalogue
    ARTICLE_CREE = "ARTICLE_CREE"
    ARTICLE_MODIFIE = "ARTICLE_MODIFIE"
    # Stock
    SEUIL_MODIFIE = "SEUIL_MODIFIE"


class JournalImmuable(Exception):
    """Tentative de modification ou de suppression d'une entrée du journal."""


class JournalAuditQuerySet(models.QuerySet["JournalAudit"]):
    def update(self, **kwargs: Any) -> int:
        raise JournalImmuable("Le journal d'audit est en ajout seul.")

    def delete(self) -> tuple[int, dict[str, int]]:
        raise JournalImmuable("Le journal d'audit est en ajout seul.")


class JournalAudit(models.Model):
    horodatage = models.DateTimeField(default=timezone.now, db_index=True)
    auteur = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
    )
    action = models.CharField(max_length=64, db_index=True)
    entite = models.CharField(max_length=64)
    entite_id = models.CharField(max_length=64, blank=True)
    details = models.JSONField(default=dict, blank=True, encoder=DjangoJSONEncoder)
    adresse_ip = models.GenericIPAddressField(null=True, blank=True)
    request_id = models.CharField(max_length=64, blank=True)

    objects = JournalAuditQuerySet.as_manager()

    class Meta:
        ordering = ("-horodatage", "-id")
        verbose_name = "entrée du journal d'audit"
        verbose_name_plural = "journal d'audit"
        indexes = (
            models.Index(fields=("entite", "entite_id"), name="audit_entite_idx"),
            models.Index(fields=("auteur", "horodatage"), name="audit_auteur_idx"),
        )

    def __str__(self) -> str:
        return f"{self.horodatage:%Y-%m-%d %H:%M:%S} {self.action} {self.entite}:{self.entite_id}"

    def save(self, *args: Any, **kwargs: Any) -> None:
        if not self._state.adding:
            raise JournalImmuable("Le journal d'audit est en ajout seul.")
        super().save(*args, **kwargs)

    def delete(self, *args: Any, **kwargs: Any) -> tuple[int, dict[str, int]]:
        raise JournalImmuable("Le journal d'audit est en ajout seul.")
