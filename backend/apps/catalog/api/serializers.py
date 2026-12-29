from __future__ import annotations

from rest_framework import serializers

from apps.catalog.models import Emballage, Produit

MONTANT_MAX = 100_000_000  # FCFA


class EmballageSerializer(serializers.ModelSerializer[Emballage]):
    class Meta:
        model = Emballage
        fields = ("id", "nom", "montant_consigne", "actif")
        read_only_fields = fields


class EmballageResumeSerializer(serializers.ModelSerializer[Emballage]):
    class Meta:
        model = Emballage
        fields = ("id", "nom", "montant_consigne")
        read_only_fields = fields


class ProduitSerializer(serializers.ModelSerializer[Produit]):
    emballage = EmballageResumeSerializer(read_only=True, allow_null=True)

    class Meta:
        model = Produit
        fields = ("id", "nom", "prix", "emballage", "emballages_par_unite", "actif")
        read_only_fields = fields


class EmballageEcritureSerializer(serializers.ModelSerializer[Emballage]):
    montant_consigne = serializers.IntegerField(min_value=0, max_value=MONTANT_MAX)

    class Meta:
        model = Emballage
        fields = ("nom", "montant_consigne", "actif")


class ProduitEcritureSerializer(serializers.ModelSerializer[Produit]):
    prix = serializers.IntegerField(min_value=1, max_value=MONTANT_MAX)
    emballages_par_unite = serializers.IntegerField(
        min_value=1, max_value=1000, allow_null=True, required=False
    )

    class Meta:
        model = Produit
        fields = ("nom", "prix", "emballage", "emballages_par_unite", "actif")
        # La cohérence de la consigne est vérifiée par le service (création et modification).
        validators: list[object] = []
