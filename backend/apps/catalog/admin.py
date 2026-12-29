from __future__ import annotations

from django.contrib import admin

from apps.accounts.admin import LectureSeuleAdmin
from apps.catalog.models import Emballage, Produit


@admin.register(Produit)
class ProduitAdmin(LectureSeuleAdmin):
    list_display = ("nom", "prix", "emballage", "actif")
    list_filter = ("actif",)
    search_fields = ("nom",)


@admin.register(Emballage)
class EmballageAdmin(LectureSeuleAdmin):
    list_display = ("nom", "montant_consigne", "actif")
    list_filter = ("actif",)
    search_fields = ("nom",)
