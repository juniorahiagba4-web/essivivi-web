"""Articles : produits vendus et emballages consignés (vides).

Un article n'est jamais supprimé (l'historique du stock et des commandes s'y
rattache) : il est désactivé.
"""

from __future__ import annotations

from typing import Any

from django.db import models
from django.db.models.functions import Lower
from django.utils import timezone


class TypeArticle(models.TextChoices):
    PRODUIT = "PRODUIT", "Produit"
    EMBALLAGE = "EMBALLAGE", "Emballage consigné"


class Article(models.Model):
    """Ce qui se stocke. Toujours créé via ``Produit`` ou ``Emballage``."""

    nom = models.CharField(max_length=120)
    type = models.CharField(max_length=16, choices=TypeArticle.choices, editable=False)
    actif = models.BooleanField(default=True)
    cree_le = models.DateTimeField(default=timezone.now, editable=False)

    class Meta:
        ordering = ("nom", "id")
        verbose_name = "article"
        constraints = (
            models.UniqueConstraint("type", Lower("nom"), name="article_nom_unique"),
            models.CheckConstraint(
                condition=models.Q(type__in=TypeArticle.values), name="article_type_valide"
            ),
        )

    def __str__(self) -> str:
        return self.nom


class Emballage(Article):
    """Emballage consigné (casier, bonbonne). Son stock est celui des vides."""

    # Lien parent nommé : évite un conflit entre l'accès inverse et ``Produit.emballage``.
    article = models.OneToOneField(
        Article, on_delete=models.CASCADE, parent_link=True, related_name="en_emballage"
    )
    montant_consigne = models.PositiveIntegerField(help_text="FCFA")

    class Meta:
        verbose_name = "emballage"

    def save(self, *args: Any, **kwargs: Any) -> None:
        self.type = TypeArticle.EMBALLAGE
        super().save(*args, **kwargs)


class Produit(Article):
    article = models.OneToOneField(
        Article, on_delete=models.CASCADE, parent_link=True, related_name="en_produit"
    )
    prix = models.PositiveIntegerField(help_text="FCFA")
    # Consigne (RG15) : les deux champs vont ensemble, ou aucun.
    emballage = models.ForeignKey(
        Emballage, on_delete=models.PROTECT, null=True, blank=True, related_name="produits"
    )
    emballages_par_unite = models.PositiveSmallIntegerField(null=True, blank=True)

    class Meta:
        verbose_name = "produit"
        constraints = (
            models.CheckConstraint(condition=models.Q(prix__gt=0), name="produit_prix_positif"),
            models.CheckConstraint(
                condition=models.Q(emballage__isnull=True, emballages_par_unite__isnull=True)
                | models.Q(
                    emballage__isnull=False,
                    emballages_par_unite__isnull=False,
                    emballages_par_unite__gte=1,
                ),
                name="produit_consigne_complete",
            ),
        )

    def save(self, *args: Any, **kwargs: Any) -> None:
        self.type = TypeArticle.PRODUIT
        super().save(*args, **kwargs)
