"""Vues de test exerçant le gestionnaire d'erreurs RFC 9457."""

from django.core.exceptions import PermissionDenied as DjangoPermissionDenied
from django.http import Http404
from django.urls import include, path
from rest_framework import serializers
from rest_framework.exceptions import Throttled
from rest_framework.permissions import AllowAny
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.errors import CodeErreur, ErreurMetier, StockInsuffisant


class _Ligne(serializers.Serializer[None]):
    quantite = serializers.IntegerField(min_value=1)


class _Commande(serializers.Serializer[None]):
    lignes = _Ligne(many=True)


class _Vue(APIView):
    authentication_classes = ()
    permission_classes = (AllowAny,)
    throttle_classes = ()

    def get(self, request: Request, cas: str) -> Response:
        if cas == "metier":
            raise StockInsuffisant("Stock libre insuffisant.", extensions={"produit": "p1"})
        if cas == "metier-code":
            raise ErreurMetier("Refus", code=CodeErreur.REFUS_MAX_ATTEINT, status_http=409)
        if cas == "throttle":
            raise Throttled(wait=42)
        if cas == "validation":
            _Commande(data={"lignes": [{"quantite": 0}]}).is_valid(raise_exception=True)
        if cas == "http404":
            raise Http404
        if cas == "interdit":
            raise DjangoPermissionDenied
        if cas == "inattendue":
            raise RuntimeError("secret interne: mot de passe postgres")
        return Response({"ok": True})

    def post(self, request: Request, cas: str) -> Response:
        return Response(request.data)


urlpatterns = [
    path("test/<str:cas>", _Vue.as_view()),
    path("api/v1/", include("apps.core.urls")),
]
