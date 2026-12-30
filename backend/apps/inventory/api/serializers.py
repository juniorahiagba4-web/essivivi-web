from __future__ import annotations

from rest_framework import serializers

from apps.catalog.models import Article
from apps.inventory.models import (
    CHOIX_TYPES_MANUELS,
    Alerte,
    Emplacement,
    MouvementStock,
    Stock,
)

QUANTITE_MAX = 1_000_000


class ArticleResumeSerializer(serializers.ModelSerializer[Article]):
    class Meta:
        model = Article
        fields = ("id", "nom", "type")
        read_only_fields = fields


class EmplacementSerializer(serializers.ModelSerializer[Emplacement]):
    class Meta:
        model = Emplacement
        fields = ("id", "type", "nom")
        read_only_fields = fields


class StockSerializer(serializers.ModelSerializer[Stock]):
    emplacement = EmplacementSerializer(read_only=True)
    article = ArticleResumeSerializer(read_only=True)
    libre = serializers.IntegerField(read_only=True)

    class Meta:
        model = Stock
        fields = ("id", "emplacement", "article", "quantite", "reserve", "libre", "seuil")
        read_only_fields = fields


class SeuilSerializer(serializers.Serializer[Stock]):
    emplacement = serializers.PrimaryKeyRelatedField(queryset=Emplacement.objects.all())
    article = serializers.PrimaryKeyRelatedField(queryset=Article.objects.all())
    seuil = serializers.IntegerField(min_value=0, max_value=QUANTITE_MAX, allow_null=True)


class MouvementSerializer(serializers.ModelSerializer[MouvementStock]):
    article = ArticleResumeSerializer(read_only=True)
    source = EmplacementSerializer(  # type: ignore[assignment]
        read_only=True, allow_null=True
    )
    destination = EmplacementSerializer(read_only=True, allow_null=True)
    auteur_nom = serializers.CharField(source="auteur", read_only=True)
    correction = serializers.SerializerMethodField()

    class Meta:
        model = MouvementStock
        fields = (
            "id",
            "horodatage",
            "type",
            "article",
            "quantite",
            "source",
            "destination",
            "source_quantite_avant",
            "source_quantite_apres",
            "source_reserve_avant",
            "source_reserve_apres",
            "destination_quantite_avant",
            "destination_quantite_apres",
            "destination_reserve_avant",
            "destination_reserve_apres",
            "auteur",
            "auteur_nom",
            "motif",
            "corrige",
            "correction",
        )
        read_only_fields = fields

    def get_correction(self, obj: MouvementStock) -> int | None:
        """Identifiant du mouvement qui a corrigé celui-ci, s'il existe."""
        correction = getattr(obj, "correction", None)
        return correction.pk if correction is not None else None


class SaisieMouvementSerializer(serializers.Serializer[MouvementStock]):
    type = serializers.ChoiceField(choices=CHOIX_TYPES_MANUELS)
    article = serializers.PrimaryKeyRelatedField(queryset=Article.objects.all())
    quantite = serializers.IntegerField(min_value=1, max_value=QUANTITE_MAX)
    # ``source`` est aussi un argument de DRF, sans conflit pour un nom de champ déclaré.
    source = serializers.PrimaryKeyRelatedField(  # type: ignore[assignment]
        queryset=Emplacement.objects.select_related("livreur__user"),
        required=False,
        allow_null=True,
    )
    destination = serializers.PrimaryKeyRelatedField(
        queryset=Emplacement.objects.select_related("livreur__user"),
        required=False,
        allow_null=True,
    )
    motif = serializers.CharField(max_length=255, required=False, allow_blank=True, default="")


class CorrectionSerializer(serializers.Serializer[MouvementStock]):
    motif = serializers.CharField(max_length=255)


class AlerteSerializer(serializers.ModelSerializer[Alerte]):
    emplacement = EmplacementSerializer(source="stock.emplacement", read_only=True)
    article = ArticleResumeSerializer(source="stock.article", read_only=True)

    class Meta:
        model = Alerte
        fields = (
            "id",
            "type",
            "stock",
            "emplacement",
            "article",
            "libre_au_declenchement",
            "seuil_au_declenchement",
            "creee_le",
            "resolue_le",
        )
        read_only_fields = fields
