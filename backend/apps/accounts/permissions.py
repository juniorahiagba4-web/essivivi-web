"""Permissions par rôle. Le contrôle par objet se fait dans chaque vue
(``get_queryset`` filtré par utilisateur) et dans les services."""

from __future__ import annotations

from typing import Any

from rest_framework.permissions import BasePermission
from rest_framework.request import Request

from apps.accounts.models import Role


class _ParRole(BasePermission):
    roles: frozenset[str] = frozenset()

    def has_permission(self, request: Request, view: Any) -> bool:
        user = request.user
        return bool(
            user is not None
            and user.is_authenticated
            and user.is_active
            and getattr(user, "role", None) in self.roles
        )


class EstClient(_ParRole):
    roles = frozenset({Role.CLIENT})


class EstLivreur(_ParRole):
    roles = frozenset({Role.LIVREUR})


class EstGestionnaire(_ParRole):
    """Gestionnaire ou administrateur (l'admin fait tout ce que fait le gestionnaire)."""

    roles = frozenset({Role.GESTIONNAIRE, Role.ADMIN})


class EstAdmin(_ParRole):
    roles = frozenset({Role.ADMIN})


class EstAdminVerifieOTP(BasePermission):
    """Admin connecté par session avec un second facteur vérifié (admin Django, docs)."""

    def has_permission(self, request: Request, view: Any) -> bool:
        user = request.user
        verifie = getattr(user, "is_verified", None)
        return bool(
            user is not None
            and user.is_authenticated
            and getattr(user, "est_admin", False)
            and user.is_active
            and callable(verifie)
            and verifie()
        )
