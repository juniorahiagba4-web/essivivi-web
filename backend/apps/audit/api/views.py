"""Consultation du journal d'audit (ADMIN uniquement, lecture seule)."""

from __future__ import annotations

import django_filters
from django.db.models import QuerySet
from drf_spectacular.utils import extend_schema
from rest_framework import mixins, serializers, viewsets

from apps.accounts.permissions import EstAdmin
from apps.audit.models import JournalAudit


class JournalAuditSerializer(serializers.ModelSerializer[JournalAudit]):
    auteur_nom = serializers.SerializerMethodField()

    class Meta:
        model = JournalAudit
        fields = (
            "id",
            "horodatage",
            "auteur",
            "auteur_nom",
            "action",
            "entite",
            "entite_id",
            "details",
            "adresse_ip",
            "request_id",
        )
        read_only_fields = fields

    def get_auteur_nom(self, obj: JournalAudit) -> str | None:
        return str(obj.auteur) if obj.auteur_id else None


class JournalAuditFiltre(django_filters.FilterSet):  # type: ignore[misc]
    depuis = django_filters.IsoDateTimeFilter(field_name="horodatage", lookup_expr="gte")
    jusqua = django_filters.IsoDateTimeFilter(field_name="horodatage", lookup_expr="lt")

    class Meta:
        model = JournalAudit
        fields = ("action", "auteur", "entite", "entite_id")


@extend_schema(tags=["audit"])
class JournalAuditViewSet(
    mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet[JournalAudit]
):
    permission_classes = (EstAdmin,)
    serializer_class = JournalAuditSerializer
    filterset_class = JournalAuditFiltre

    def get_queryset(self) -> QuerySet[JournalAudit]:
        return JournalAudit.objects.select_related("auteur").all()
