"""Sondes de santé et gestionnaires d'erreurs Django au format RFC 9457."""

from __future__ import annotations

from django.core.cache import cache
from django.db import connection
from django.http import HttpRequest, JsonResponse
from drf_spectacular.utils import extend_schema, inline_serializer
from rest_framework import serializers, status
from rest_framework.permissions import AllowAny
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.errors import CodeErreur
from apps.core.exceptions import TYPE_CONTENU, corps_probleme
from apps.core.logging import get_logger

logger = get_logger(__name__)

_ReponseSante = inline_serializer("ReponseSante", fields={"statut": serializers.CharField()})


class SanteVivanteView(APIView):
    """Le processus répond (sonde *liveness*), sans dépendance externe."""

    authentication_classes = ()
    permission_classes = (AllowAny,)
    throttle_classes = ()

    @extend_schema(responses={200: _ReponseSante}, tags=["santé"])
    def get(self, request: Request) -> Response:
        return Response({"statut": "ok"})


class SantePreteView(APIView):
    """Les dépendances (base, cache) répondent (sonde *readiness*)."""

    authentication_classes = ()
    permission_classes = (AllowAny,)
    throttle_classes = ()

    @extend_schema(responses={200: _ReponseSante, 503: _ReponseSante}, tags=["santé"])
    def get(self, request: Request) -> Response:
        if _base_disponible() and _cache_disponible():
            return Response({"statut": "ok"})
        return Response({"statut": "indisponible"}, status=status.HTTP_503_SERVICE_UNAVAILABLE)


def _base_disponible() -> bool:
    try:
        with connection.cursor() as curseur:
            curseur.execute("SELECT 1")
    except Exception:  # la sonde doit répondre quoi qu'il arrive
        logger.warning("sante_base_indisponible", exc_info=True)
        return False
    return True


def _cache_disponible() -> bool:
    try:
        cache.set("sante:ping", "1", timeout=5)
        lisible: bool = cache.get("sante:ping") == "1"
    except Exception:  # la sonde doit répondre quoi qu'il arrive
        logger.warning("sante_cache_indisponible", exc_info=True)
        return False
    if not lisible:
        logger.warning("sante_cache_illisible")
    return lisible


def erreur_404(request: HttpRequest, exception: Exception | None = None) -> JsonResponse:
    corps = corps_probleme(
        code=CodeErreur.RESSOURCE_INTROUVABLE,
        status_http=404,
        detail="La ressource demandée n'existe pas.",
        instance=request.path,
    )
    return JsonResponse(corps, status=404, content_type=TYPE_CONTENU)


def erreur_500(request: HttpRequest) -> JsonResponse:
    corps = corps_probleme(
        code=CodeErreur.ERREUR_INTERNE,
        status_http=500,
        detail="Une erreur interne est survenue. Communiquez l'identifiant request_id au support.",
        instance=request.path,
    )
    return JsonResponse(corps, status=500, content_type=TYPE_CONTENU)
