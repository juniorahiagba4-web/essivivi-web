"""Gestionnaire d'exceptions DRF au format RFC 9457 (Problem Details).

Toute erreur de l'API, y compris inattendue, sort sous la forme :

    {"type", "title", "status", "detail", "instance", "code", "request_id", ["errors"]}

avec le type de contenu ``application/problem+json``. Une erreur inattendue ne
divulgue jamais de détail interne : elle est journalisée avec son identifiant de
corrélation, que le client peut communiquer au support.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

from django.core.exceptions import PermissionDenied as DjangoPermissionDenied
from django.http import Http404, HttpRequest
from rest_framework import exceptions as drf_exc
from rest_framework import status
from rest_framework.response import Response

from apps.core.errors import TITRES, CodeErreur, ErreurMetier, type_probleme
from apps.core.logging import get_logger
from apps.core.middleware import request_id_courant

logger = get_logger(__name__)

TYPE_CONTENU = "application/problem+json"

_CORRESPONDANCES: tuple[tuple[type[drf_exc.APIException], CodeErreur], ...] = (
    (drf_exc.ValidationError, CodeErreur.VALIDATION),
    (drf_exc.ParseError, CodeErreur.REQUETE_MALFORMEE),
    (drf_exc.NotAuthenticated, CodeErreur.NON_AUTHENTIFIE),
    (drf_exc.AuthenticationFailed, CodeErreur.NON_AUTHENTIFIE),
    (drf_exc.PermissionDenied, CodeErreur.ACCES_REFUSE),
    (drf_exc.NotFound, CodeErreur.RESSOURCE_INTROUVABLE),
    (drf_exc.MethodNotAllowed, CodeErreur.METHODE_NON_AUTORISEE),
    (drf_exc.NotAcceptable, CodeErreur.NON_ACCEPTABLE),
    (drf_exc.UnsupportedMediaType, CodeErreur.TYPE_MEDIA_NON_SUPPORTE),
    (drf_exc.Throttled, CodeErreur.TROP_DE_REQUETES),
)


def corps_probleme(
    *,
    code: CodeErreur,
    status_http: int,
    detail: str,
    instance: str | None,
    extensions: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Construit le corps RFC 9457 (réutilisé hors DRF, ex. handler404)."""
    corps: dict[str, Any] = {
        "type": type_probleme(code),
        "title": TITRES[code],
        "status": status_http,
        "detail": detail,
        "instance": instance,
        "code": code.value,
        "request_id": request_id_courant(),
    }
    if extensions:
        corps.update({k: v for k, v in extensions.items() if k not in corps})
    return corps


def _aplatir_erreurs(donnees: Any, prefixe: str = "") -> list[dict[str, str]]:
    """Transforme les erreurs DRF imbriquées en liste ``{champ, message, code}``."""
    resultat: list[dict[str, str]] = []
    if isinstance(donnees, Mapping):
        for cle, valeur in donnees.items():
            if isinstance(cle, int):  # erreurs d'une liste (many=True) indexées par position
                chemin = f"{prefixe}[{cle}]"
            else:
                chemin = f"{prefixe}.{cle}" if prefixe else str(cle)
            resultat.extend(_aplatir_erreurs(valeur, chemin))
    elif isinstance(donnees, Sequence) and not isinstance(donnees, str):
        for index, valeur in enumerate(donnees):
            # Une liste de messages pour un même champ garde le chemin du champ.
            chemin = (
                prefixe
                if isinstance(valeur, str)
                else (f"{prefixe}[{index}]" if prefixe else f"[{index}]")
            )
            resultat.extend(_aplatir_erreurs(valeur, chemin))
    else:
        code = getattr(donnees, "code", "invalid")
        resultat.append(
            {
                "champ": prefixe or "non_field_errors",
                "message": str(donnees),
                "code": str(code),
            }
        )
    return resultat


def _instance(contexte: Mapping[str, Any]) -> str | None:
    requete: HttpRequest | None = contexte.get("request")
    return requete.path if requete is not None else None


def gestionnaire_problem_details(exc: Exception, contexte: dict[str, Any]) -> Response:
    """``REST_FRAMEWORK['EXCEPTION_HANDLER']``."""
    instance = _instance(contexte)
    entetes: dict[str, str] = {}

    if isinstance(exc, ErreurMetier):
        corps = corps_probleme(
            code=exc.code,
            status_http=exc.status_http,
            detail=exc.detail,
            instance=instance,
            extensions=exc.extensions,
        )
        logger.info("erreur_metier", code=exc.code.value, status_code=exc.status_http)
        return Response(corps, status=exc.status_http, content_type=TYPE_CONTENU)

    if isinstance(exc, Http404):
        exc = drf_exc.NotFound()
    elif isinstance(exc, DjangoPermissionDenied):
        exc = drf_exc.PermissionDenied()

    if isinstance(exc, drf_exc.APIException):
        code = next(
            (c for classe, c in _CORRESPONDANCES if isinstance(exc, classe)),
            CodeErreur.ERREUR_INTERNE
            if exc.status_code >= status.HTTP_500_INTERNAL_SERVER_ERROR
            else CodeErreur.REQUETE_MALFORMEE,
        )
        extensions: dict[str, Any] = {}
        if isinstance(exc, drf_exc.ValidationError):
            detail = "Une ou plusieurs données sont invalides."
            extensions["errors"] = _aplatir_erreurs(exc.detail)
        else:
            detail = str(exc.detail)
        attente: float | None = getattr(exc, "wait", None)
        if isinstance(exc, drf_exc.Throttled) and attente is not None:
            entetes["Retry-After"] = str(int(attente))
        if getattr(exc, "auth_header", None):
            entetes["WWW-Authenticate"] = str(exc.auth_header)  # type: ignore[attr-defined]
        corps = corps_probleme(
            code=code,
            status_http=exc.status_code,
            detail=detail,
            instance=instance,
            extensions=extensions,
        )
        return Response(corps, status=exc.status_code, headers=entetes, content_type=TYPE_CONTENU)

    # Erreur inattendue : journalisée, jamais divulguée.
    logger.error("erreur_non_geree", exc_type=type(exc).__name__, exc_info=exc)
    corps = corps_probleme(
        code=CodeErreur.ERREUR_INTERNE,
        status_http=status.HTTP_500_INTERNAL_SERVER_ERROR,
        detail="Une erreur interne est survenue. Communiquez l'identifiant request_id au support.",
        instance=instance,
    )
    return Response(corps, status=status.HTTP_500_INTERNAL_SERVER_ERROR, content_type=TYPE_CONTENU)
