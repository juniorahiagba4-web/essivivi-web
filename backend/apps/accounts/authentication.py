"""Authentification DRF par JWT avec révocation immédiate et 2FA staff."""

from __future__ import annotations

from typing import Any, cast

from rest_framework.exceptions import AuthenticationFailed
from rest_framework_simplejwt.authentication import JWTAuthentication
from rest_framework_simplejwt.tokens import Token

from apps.accounts.models import User


class AuthentificationJWT(JWTAuthentication):
    """Ajoute à simplejwt :

    - la comparaison ``ver`` / ``User.version_jetons`` (déconnexion, changement
      de mot de passe, désactivation : effet immédiat, pas à l'expiration) ;
    - le refus d'un jeton staff émis sans second facteur.
    """

    def get_user(self, validated_token: Token) -> Any:
        user = cast("User", super().get_user(validated_token))
        if validated_token.get("ver") != user.version_jetons:
            raise AuthenticationFailed("Jeton révoqué.", code="token_revoked")
        if user.est_staff and not validated_token.get("mfa"):
            raise AuthenticationFailed("Double authentification requise.", code="mfa_required")
        return user
