"""Modèles transverses."""

from __future__ import annotations

from django.conf import settings
from django.core.serializers.json import DjangoJSONEncoder
from django.db import models
from django.utils import timezone


class CleIdempotence(models.Model):
    """Réponse mémorisée d'une création, pour la rejouer si le client la renvoie."""

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="+")
    cle = models.CharField(max_length=64)
    empreinte = models.CharField(max_length=64)
    statut_http = models.PositiveSmallIntegerField(default=0)
    corps = models.JSONField(null=True, encoder=DjangoJSONEncoder)
    cree_le = models.DateTimeField(default=timezone.now, db_index=True)

    class Meta:
        verbose_name = "clé d'idempotence"
        verbose_name_plural = "clés d'idempotence"
        constraints = (
            models.UniqueConstraint(fields=("user", "cle"), name="cle_idempotence_unique"),
        )

    def __str__(self) -> str:
        return f"{self.cle} ({self.user_id})"
