"""Catalogue : lecture pour tous les comptes, écriture pour les gestionnaires."""

from __future__ import annotations

from typing import Any, cast

import django_filters
from django.db.models import QuerySet
from drf_spectacular.utils import extend_schema
from rest_framework import mixins, status, viewsets
from rest_framework.permissions import SAFE_METHODS, BasePermission, IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response

from apps.accounts.models import User
from apps.accounts.permissions import EstGestionnaire
from apps.catalog import services
from apps.catalog.api import serializers as s
from apps.catalog.models import Emballage, Produit


class ArticleFiltre(django_filters.FilterSet):  # type: ignore[misc]
    actif = django_filters.BooleanFilter()
    recherche = django_filters.CharFilter(field_name="nom", lookup_expr="icontains")


class _LectureTousEcritureGestionnaire:
    def get_permissions(self) -> list[BasePermission]:
        request: Request = self.request  # type: ignore[attr-defined]
        return [IsAuthenticated() if request.method in SAFE_METHODS else EstGestionnaire()]


def _voit_les_inactifs(request: Request) -> bool:
    return bool(getattr(request.user, "est_staff", False))


@extend_schema(tags=["catalogue"])
class ProduitViewSet(
    _LectureTousEcritureGestionnaire,
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    viewsets.GenericViewSet[Produit],
):
    serializer_class = s.ProduitSerializer
    filterset_class = ArticleFiltre
    queryset = Produit.objects.select_related("emballage")

    def get_queryset(self) -> QuerySet[Produit]:
        qs = super().get_queryset()
        return qs if _voit_les_inactifs(self.request) else qs.filter(actif=True)

    @extend_schema(request=s.ProduitEcritureSerializer, responses={201: s.ProduitSerializer})
    def create(self, request: Request) -> Response:
        entree = s.ProduitEcritureSerializer(data=request.data)
        entree.is_valid(raise_exception=True)
        produit = services.creer_produit(cast("User", request.user), entree.validated_data, request)
        return Response(s.ProduitSerializer(produit).data, status=status.HTTP_201_CREATED)

    @extend_schema(request=s.ProduitEcritureSerializer, responses={200: s.ProduitSerializer})
    def partial_update(self, request: Request, **kwargs: Any) -> Response:
        entree = s.ProduitEcritureSerializer(data=request.data, partial=True)
        entree.is_valid(raise_exception=True)
        produit = services.modifier_produit(
            cast("User", request.user), self.get_object(), entree.validated_data, request
        )
        return Response(s.ProduitSerializer(produit).data)


@extend_schema(tags=["catalogue"])
class EmballageViewSet(
    _LectureTousEcritureGestionnaire,
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    viewsets.GenericViewSet[Emballage],
):
    serializer_class = s.EmballageSerializer
    filterset_class = ArticleFiltre
    queryset = Emballage.objects.all()

    def get_queryset(self) -> QuerySet[Emballage]:
        qs = super().get_queryset()
        return qs if _voit_les_inactifs(self.request) else qs.filter(actif=True)

    @extend_schema(request=s.EmballageEcritureSerializer, responses={201: s.EmballageSerializer})
    def create(self, request: Request) -> Response:
        entree = s.EmballageEcritureSerializer(data=request.data)
        entree.is_valid(raise_exception=True)
        emballage = services.creer_emballage(
            cast("User", request.user), entree.validated_data, request
        )
        return Response(s.EmballageSerializer(emballage).data, status=status.HTTP_201_CREATED)

    @extend_schema(request=s.EmballageEcritureSerializer, responses={200: s.EmballageSerializer})
    def partial_update(self, request: Request, **kwargs: Any) -> Response:
        entree = s.EmballageEcritureSerializer(data=request.data, partial=True)
        entree.is_valid(raise_exception=True)
        emballage = services.modifier_emballage(
            cast("User", request.user), self.get_object(), entree.validated_data, request
        )
        return Response(s.EmballageSerializer(emballage).data)
