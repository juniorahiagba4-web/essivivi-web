"""Middlewares transverses : corrélation des requêtes et en-têtes de sécurité."""

from __future__ import annotations

import re
import time
import uuid
from collections.abc import Callable
from contextvars import ContextVar

import structlog
from django.conf import settings
from django.http import HttpRequest, HttpResponse

from apps.core.logging import get_logger

logger = get_logger("essivivi.requete")

ENTETE_REQUEST_ID = "X-Request-ID"
# N'accepte qu'un identifiant au format sûr (évite l'injection dans les journaux).
_FORMAT_REQUEST_ID = re.compile(r"^[A-Za-z0-9-]{8,64}$")

_request_id: ContextVar[str | None] = ContextVar("request_id", default=None)


def request_id_courant() -> str | None:
    """Identifiant de corrélation de la requête en cours (ou ``None``)."""
    return _request_id.get()


class RequestIDMiddleware:
    """Attribue un identifiant de corrélation à chaque requête et la journalise.

    L'identifiant entrant (``X-Request-ID``, posé par le reverse proxy ou le BFF)
    est réutilisé s'il est bien formé, sinon un UUID4 est généré. Il est renvoyé
    dans la réponse et ajouté à chaque ligne de journal.
    """

    def __init__(self, get_response: Callable[[HttpRequest], HttpResponse]) -> None:
        self.get_response = get_response

    def __call__(self, request: HttpRequest) -> HttpResponse:
        entrant = request.headers.get(ENTETE_REQUEST_ID, "")
        request_id = entrant if _FORMAT_REQUEST_ID.fullmatch(entrant) else uuid.uuid4().hex
        jeton = _request_id.set(request_id)
        structlog.contextvars.clear_contextvars()
        structlog.contextvars.bind_contextvars(request_id=request_id)
        debut = time.perf_counter()
        try:
            response = self.get_response(request)
            response[ENTETE_REQUEST_ID] = request_id
            logger.info(
                "requete",
                method=request.method,
                path=request.path,  # jamais la query string (peut contenir des données)
                status_code=response.status_code,
                duree_ms=round((time.perf_counter() - debut) * 1000, 1),
            )
            return response
        finally:
            structlog.contextvars.clear_contextvars()
            _request_id.reset(jeton)


# CSP de l'API : elle ne sert que du JSON, rien ne doit s'exécuter.
CSP_API = "default-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'"
# CSP des pages HTML internes (admin Django, documentation hors production).
CSP_PAGES_INTERNES = (
    "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; "
    "script-src 'self'; frame-ancestors 'none'; base-uri 'self'; form-action 'self'"
)
PERMISSIONS_POLICY = (
    "accelerometer=(), camera=(), geolocation=(), gyroscope=(), magnetometer=(), "
    "microphone=(), payment=(), usb=(), interest-cohort=()"
)


class SecurityHeadersMiddleware:
    """Ajoute CSP, Permissions-Policy et interdit la mise en cache de l'API."""

    def __init__(self, get_response: Callable[[HttpRequest], HttpResponse]) -> None:
        self.get_response = get_response

    def _est_page_interne(self, chemin: str) -> bool:
        prefixes = ["/api/v1/docs/", "/static/"]
        if settings.DJANGO_ADMIN_URL:
            prefixes.append("/" + settings.DJANGO_ADMIN_URL.lstrip("/"))
        return any(chemin.startswith(p) for p in prefixes)

    def __call__(self, request: HttpRequest) -> HttpResponse:
        response = self.get_response(request)
        interne = self._est_page_interne(request.path)
        response.headers.setdefault(
            "Content-Security-Policy", CSP_PAGES_INTERNES if interne else CSP_API
        )
        response.headers.setdefault("Permissions-Policy", PERMISSIONS_POLICY)
        if request.path.startswith("/api/"):
            response.headers.setdefault("Cache-Control", "no-store")
        return response
