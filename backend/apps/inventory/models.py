"""Emplacements, soldes et mouvements de stock.

Les soldes (``Stock``) ne changent que par ``services.enregistrer_mouvement()``.
Les mouvements sont en ajout seul (RG13), garanti par le modèle, le queryset et
un trigger PostgreSQL (migration ``0002``).
"""

from __future__ import annotations

from typing import Any

from django.conf import settings
from django.db import models
from django.db.models import F, Q
from django.utils import timezone

from apps.accounts.models import LivreurProfile
from apps.catalog.models import Article


class TypeEmplacement(models.TextChoices):
    MAGASIN = "MAGASIN", "Magasin"
    LIVREUR = "LIVREUR", "Livreur"


class Emplacement(models.Model):
    type = models.CharField(max_length=16, choices=TypeEmplacement.choices)
    nom = models.CharField(max_length=120)
    livreur = models.OneToOneField(
        LivreurProfile,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="emplacement",
    )

    class Meta:
        ordering = ("id",)
        verbose_name = "emplacement"
        constraints = (
            models.UniqueConstraint(
                fields=("type",), condition=Q(type="MAGASIN"), name="emplacement_magasin_unique"
            ),
            models.CheckConstraint(
                condition=Q(type="MAGASIN", livreur__isnull=True)
                | Q(type="LIVREUR", livreur__isnull=False),
                name="emplacement_livreur_coherent",
            ),
        )

    def __str__(self) -> str:
        return self.nom


class Stock(models.Model):
    """Solde d'un article dans un emplacement. Libre = quantité moins réservé."""

    emplacement = models.ForeignKey(Emplacement, on_delete=models.PROTECT, related_name="stocks")
    article = models.ForeignKey(Article, on_delete=models.PROTECT, related_name="stocks")
    quantite = models.PositiveIntegerField(default=0)
    reserve = models.PositiveIntegerField(default=0)
    seuil = models.PositiveIntegerField(null=True, blank=True)  # nul : pas d'alerte (RG16)

    class Meta:
        ordering = ("id",)
        verbose_name = "stock"
        constraints = (
            models.UniqueConstraint(fields=("emplacement", "article"), name="stock_unique"),
            models.CheckConstraint(
                condition=Q(reserve__lte=F("quantite")), name="stock_reserve_couvert"
            ),
        )

    def __str__(self) -> str:
        return f"{self.article} @ {self.emplacement} : {self.quantite} (réservé {self.reserve})"

    @property
    def libre(self) -> int:
        return self.quantite - self.reserve


class TypeMouvement(models.TextChoices):
    ENTREE = "ENTREE", "Entrée"
    SORTIE = "SORTIE", "Sortie"
    TRANSFERT = "TRANSFERT", "Transfert"
    RESERVATION = "RESERVATION", "Réservation"
    LIBERATION = "LIBERATION", "Libération"
    LIVRAISON = "LIVRAISON", "Livraison"
    RECUPERATION_VIDES = "RECUPERATION_VIDES", "Récupération de vides"
    AJUSTEMENT = "AJUSTEMENT", "Ajustement"
    CORRECTION = "CORRECTION", "Correction"


# Types saisis à la main ; les autres naissent d'une commande ou d'une correction.
CHOIX_TYPES_MANUELS = [
    (t.value, t.label)
    for t in (
        TypeMouvement.ENTREE,
        TypeMouvement.SORTIE,
        TypeMouvement.TRANSFERT,
        TypeMouvement.AJUSTEMENT,
    )
]


class MouvementImmuable(Exception):
    """Tentative de modification ou de suppression d'un mouvement (RG13)."""


_MSG_IMMUABLE = "Un mouvement ne se modifie pas : enregistrez une correction."


class MouvementStockQuerySet(models.QuerySet["MouvementStock"]):
    def update(self, **kwargs: Any) -> int:
        raise MouvementImmuable(_MSG_IMMUABLE)

    def delete(self) -> tuple[int, dict[str, int]]:
        raise MouvementImmuable(_MSG_IMMUABLE)


class MouvementStock(models.Model):
    """Mouvement (RG14). Source ou destination nulle : extérieur (fournisseur, client)."""

    article = models.ForeignKey(Article, on_delete=models.PROTECT, related_name="+")
    type = models.CharField(max_length=20, choices=TypeMouvement.choices)
    quantite = models.PositiveIntegerField()
    source = models.ForeignKey(
        Emplacement, on_delete=models.PROTECT, null=True, blank=True, related_name="+"
    )
    destination = models.ForeignKey(
        Emplacement, on_delete=models.PROTECT, null=True, blank=True, related_name="+"
    )
    source_quantite_avant = models.PositiveIntegerField(null=True, blank=True)
    source_quantite_apres = models.PositiveIntegerField(null=True, blank=True)
    source_reserve_avant = models.PositiveIntegerField(null=True, blank=True)
    source_reserve_apres = models.PositiveIntegerField(null=True, blank=True)
    destination_quantite_avant = models.PositiveIntegerField(null=True, blank=True)
    destination_quantite_apres = models.PositiveIntegerField(null=True, blank=True)
    destination_reserve_avant = models.PositiveIntegerField(null=True, blank=True)
    destination_reserve_apres = models.PositiveIntegerField(null=True, blank=True)
    auteur = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    horodatage = models.DateTimeField(default=timezone.now, db_index=True)
    motif = models.CharField(max_length=255, blank=True)
    # Mouvement inversé par cette correction ; unique : une seule correction possible.
    corrige = models.OneToOneField(
        "self", on_delete=models.PROTECT, null=True, blank=True, related_name="correction"
    )

    objects = MouvementStockQuerySet.as_manager()

    class Meta:
        ordering = ("-horodatage", "-id")
        verbose_name = "mouvement de stock"
        verbose_name_plural = "mouvements de stock"
        indexes = (models.Index(fields=("article", "-horodatage"), name="mvt_article_idx"),)
        constraints = (
            models.CheckConstraint(condition=Q(quantite__gt=0), name="mvt_quantite_positive"),
            models.CheckConstraint(
                condition=Q(source__isnull=False) | Q(destination__isnull=False),
                name="mvt_un_cote_au_moins",
            ),
            models.CheckConstraint(
                condition=Q(source__isnull=True)
                | Q(destination__isnull=True)
                | ~Q(source=F("destination")),
                name="mvt_cotes_distincts",
            ),
            models.CheckConstraint(
                condition=Q(type="CORRECTION", corrige__isnull=False)
                | (~Q(type="CORRECTION") & Q(corrige__isnull=True)),
                name="mvt_correction_coherente",
            ),
        )

    def __str__(self) -> str:
        return f"{self.type} {self.quantite} x {self.article}"

    def save(self, *args: Any, **kwargs: Any) -> None:
        if not self._state.adding:
            raise MouvementImmuable(_MSG_IMMUABLE)
        super().save(*args, **kwargs)

    def delete(self, *args: Any, **kwargs: Any) -> tuple[int, dict[str, int]]:
        raise MouvementImmuable(_MSG_IMMUABLE)


class TypeAlerte(models.TextChoices):
    STOCK_BAS = "STOCK_BAS", "Stock bas"


class Alerte(models.Model):
    """Alerte de stock bas (RG16) ; une seule active à la fois par stock."""

    stock = models.ForeignKey(Stock, on_delete=models.PROTECT, related_name="alertes")
    type = models.CharField(max_length=16, choices=TypeAlerte.choices, default=TypeAlerte.STOCK_BAS)
    libre_au_declenchement = models.PositiveIntegerField()
    seuil_au_declenchement = models.PositiveIntegerField()
    creee_le = models.DateTimeField(default=timezone.now)
    resolue_le = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ("-creee_le", "-id")
        verbose_name = "alerte"
        constraints = (
            models.UniqueConstraint(
                fields=("stock", "type"),
                condition=Q(resolue_le__isnull=True),
                name="alerte_active_unique",
            ),
        )

    def __str__(self) -> str:
        return f"{self.type} {self.stock.article} @ {self.stock.emplacement}"
