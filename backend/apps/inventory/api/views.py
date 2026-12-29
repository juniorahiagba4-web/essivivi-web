"""Stock : lecture pour le personnel et le livreur (le sien), écriture pour le personnel."""

from __future__ import annotations

from typing import cast

import django_filters
from django.db.models import F, Q, QuerySet
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.request import Request
from rest_framework.response import Response

from apps.accounts.models import User
from apps.accounts.permissions import EstGestionnaire, EstLivreur
from apps.core.idempotence import EN_TETE, LONGUEUR_MAX, executer_idempotent
from apps.inventory import selectors, services
from apps.inventory.api import serializers as s
from apps.inventory.models import Alerte, Emplacement, MouvementStock, Stock, TypeMouvement

_CLE_IDEMPOTENCE = OpenApiParameter(
    EN_TETE,
    str,
    OpenApiParameter.HEADER,
    description=f"Clé unique par saisie ({LONGUEUR_MAX} caractères max), contre les doublons.",
)


class StockFiltre(django_filters.FilterSet):  # type: ignore[misc]
    # Filtres numériques : un identifiant hors de portée donne une liste vide, sans indice.
    emplacement = django_filters.NumberFilter(field_name="emplacement_id")
    article = django_filters.NumberFilter(field_name="article_id")
    sous_seuil = django_filters.BooleanFilter(method="filtrer_sous_seuil")

    def filtrer_sous_seuil(self, qs: QuerySet[Stock], nom: str, valeur: bool) -> QuerySet[Stock]:
        libre = F("quantite") - F("reserve")
        if valeur:
            return qs.filter(seuil__gt=libre)
        return qs.filter(Q(seuil__isnull=True) | Q(seuil__lte=libre))


class MouvementFiltre(django_filters.FilterSet):  # type: ignore[misc]
    article = django_filters.NumberFilter(field_name="article_id")
    emplacement = django_filters.NumberFilter(method="filtrer_emplacement")
    type = django_filters.ChoiceFilter(choices=TypeMouvement.choices)
    depuis = django_filters.IsoDateTimeFilter(field_name="horodatage", lookup_expr="gte")
    jusqua = django_filters.IsoDateTimeFilter(field_name="horodatage", lookup_expr="lt")

    def filtrer_emplacement(
        self, qs: QuerySet[MouvementStock], nom: str, valeur: int
    ) -> QuerySet[MouvementStock]:
        return qs.filter(Q(source_id=valeur) | Q(destination_id=valeur))


class AlerteFiltre(django_filters.FilterSet):  # type: ignore[misc]
    active = django_filters.BooleanFilter(field_name="resolue_le", lookup_expr="isnull")
    emplacement = django_filters.NumberFilter(field_name="stock__emplacement_id")


@extend_schema(tags=["stock"])
class EmplacementViewSet(
    mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet[Emplacement]
):
    permission_classes = (EstGestionnaire | EstLivreur,)
    serializer_class = s.EmplacementSerializer
    queryset = Emplacement.objects.none()

    def get_queryset(self) -> QuerySet[Emplacement]:
        return selectors.emplacements_visibles(self.request.user)


@extend_schema(tags=["stock"])
class StockViewSet(
    mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet[Stock]
):
    permission_classes = (EstGestionnaire | EstLivreur,)
    serializer_class = s.StockSerializer
    filterset_class = StockFiltre
    queryset = Stock.objects.none()

    def get_queryset(self) -> QuerySet[Stock]:
        return selectors.stocks_visibles(self.request.user)

    @extend_schema(request=s.SeuilSerializer, responses={200: s.StockSerializer})
    @action(detail=False, methods=["put"], permission_classes=(EstGestionnaire,))
    def threshold(self, request: Request) -> Response:
        entree = s.SeuilSerializer(data=request.data)
        entree.is_valid(raise_exception=True)
        d = entree.validated_data
        stock = services.definir_seuil(
            cast("User", request.user), d["emplacement"], d["article"], d["seuil"], request
        )
        return Response(s.StockSerializer(stock).data)


@extend_schema(tags=["stock"])
class MouvementViewSet(
    mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet[MouvementStock]
):
    permission_classes = (EstGestionnaire,)
    serializer_class = s.MouvementSerializer
    filterset_class = MouvementFiltre
    queryset = MouvementStock.objects.none()

    def get_queryset(self) -> QuerySet[MouvementStock]:
        return selectors.mouvements()

    @extend_schema(
        request=s.SaisieMouvementSerializer,
        responses={201: s.MouvementSerializer},
        parameters=[_CLE_IDEMPOTENCE],
    )
    def create(self, request: Request) -> Response:
        entree = s.SaisieMouvementSerializer(data=request.data)
        entree.is_valid(raise_exception=True)
        d = entree.validated_data

        def saisir() -> Response:
            return self._creee(
                services.enregistrer_mouvement(
                    type_mouvement=TypeMouvement(d["type"]),
                    article=d["article"],
                    quantite=d["quantite"],
                    auteur=cast("User", request.user),
                    source=d.get("source"),
                    destination=d.get("destination"),
                    motif=d["motif"],
                )
            )

        return executer_idempotent(request, saisir)

    @extend_schema(
        request=s.CorrectionSerializer,
        responses={201: s.MouvementSerializer},
        parameters=[_CLE_IDEMPOTENCE],
    )
    @action(detail=True, methods=["post"])
    def correct(self, request: Request, pk: str | None = None) -> Response:
        entree = s.CorrectionSerializer(data=request.data)
        entree.is_valid(raise_exception=True)
        mouvement = self.get_object()
        motif: str = entree.validated_data["motif"]
        return executer_idempotent(
            request,
            lambda: self._creee(
                services.corriger_mouvement(cast("User", request.user), mouvement, motif)
            ),
        )

    def _creee(self, mouvement: MouvementStock) -> Response:
        return Response(s.MouvementSerializer(mouvement).data, status=status.HTTP_201_CREATED)


@extend_schema(tags=["stock"])
class AlerteViewSet(
    mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet[Alerte]
):
    permission_classes = (EstGestionnaire | EstLivreur,)
    serializer_class = s.AlerteSerializer
    filterset_class = AlerteFiltre
    queryset = Alerte.objects.none()

    def get_queryset(self) -> QuerySet[Alerte]:
        return selectors.alertes_visibles(self.request.user)
