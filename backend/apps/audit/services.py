"""Écriture dans le journal d'audit (seul point d'entrée)."""

from __future__ import annotations

from collections.abc import Mapping
from typing import TYPE_CHECKING, Any

from django.http import HttpRequest
from rest_framework.request import Request

from apps.audit.models import ActionAudit, JournalAudit
from apps.core.middleware import request_id_courant
from apps.core.securite import ip_client

if TYPE_CHECKING:
    from apps.accounts.models import User


def journaliser(
    action: ActionAudit,
    *,
    auteur: User | None,
    entite: str,
    entite_id: object = "",
    details: Mapping[str, Any] | None = None,
    requete: Request | HttpRequest | None = None,
) -> JournalAudit:
    """Ajoute une entrée au journal.

    ``details`` ne contient que des identifiants et des valeurs métier : jamais
    de mot de passe, jeton, code ni donnée personnelle (e-mail, téléphone).
    """
    return JournalAudit.objects.create(
        auteur=auteur,
        action=action.value,
        entite=entite,
        entite_id=str(entite_id) if entite_id else "",
        details=dict(details or {}),
        adresse_ip=ip_client(requete) if requete is not None else None,
        request_id=request_id_courant() or "",
    )
