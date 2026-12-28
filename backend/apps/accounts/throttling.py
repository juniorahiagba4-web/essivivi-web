"""Limitation de débit des routes d'authentification, par IP et par compte."""

from __future__ import annotations

import hashlib
from typing import Any

from rest_framework.request import Request
from rest_framework.throttling import SimpleRateThrottle

from apps.accounts.validators import normaliser_identifiant

_CHAMPS_IDENTIFIANT = ("identifiant", "email")


class AuthParIPThrottle(SimpleRateThrottle):
    scope = "auth"

    def get_cache_key(self, request: Request, view: Any) -> str:
        return self.cache_format % {"scope": self.scope, "ident": self.get_ident(request)}


class AuthParCompteThrottle(SimpleRateThrottle):
    """Clé = empreinte de l'identifiant normalisé (pas de donnée personnelle en cache).

    Limite les attaques réparties sur de nombreuses IP contre un même compte,
    que le compte existe ou non (pas d'énumération).
    """

    scope = "auth_compte"

    def get_cache_key(self, request: Request, view: Any) -> str | None:
        donnees = request.data if isinstance(request.data, dict) else {}
        brut = next(
            (v for c in _CHAMPS_IDENTIFIANT if isinstance(v := donnees.get(c), str) and v),
            None,
        )
        if brut is None:
            return None
        normalise = normaliser_identifiant(brut)
        valeur = normalise[1] if normalise else brut.strip().lower()
        ident = hashlib.sha256(valeur.encode()).hexdigest()
        return self.cache_format % {"scope": self.scope, "ident": ident}


THROTTLES_AUTH = (AuthParIPThrottle, AuthParCompteThrottle)
