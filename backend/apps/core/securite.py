"""Outils de sécurité transverses : temps de réponse minimal, IP cliente."""

from __future__ import annotations

import ipaddress
import time
from typing import Any

from django.conf import settings
from django.http import HttpRequest, HttpResponseBase
from rest_framework.request import Request
from rest_framework.throttling import BaseThrottle


class DureeMinimaleMixin:
    """Garantit une durée de réponse minimale (``AUTH_DUREE_MINIMALE_S``).

    Sur les routes anonymes sensibles (connexion, inscription, réinitialisation),
    le temps de réponse ne doit pas révéler si un compte existe. Le hachage
    factice égalise déjà le coût principal ; ce plancher masque le reste
    (requêtes, envoi différé d'e-mail). Valeur nulle dans le profil ``test``.
    """

    def dispatch(self, request: HttpRequest, *args: Any, **kwargs: Any) -> HttpResponseBase:
        debut = time.monotonic()
        reponse: HttpResponseBase = super().dispatch(request, *args, **kwargs)  # type: ignore[misc]
        restant = float(settings.AUTH_DUREE_MINIMALE_S) - (time.monotonic() - debut)
        if restant > 0:
            time.sleep(restant)
        return reponse


def ip_client(requete: Request | HttpRequest) -> str | None:
    """IP du client, avec la même règle que le throttling (``NUM_PROXIES``)."""
    ident = BaseThrottle().get_ident(requete)  # type: ignore[arg-type]
    try:
        return str(ipaddress.ip_address(ident.strip()))
    except ValueError:  # en-tête X-Forwarded-For falsifié ou absent
        return None
