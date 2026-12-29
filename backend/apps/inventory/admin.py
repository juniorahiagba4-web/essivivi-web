from __future__ import annotations

from django.contrib import admin

from apps.accounts.admin import LectureSeuleAdmin
from apps.inventory.models import Alerte, Emplacement, MouvementStock, Stock


@admin.register(Emplacement)
class EmplacementAdmin(LectureSeuleAdmin):
    list_display = ("nom", "type")


@admin.register(Stock)
class StockAdmin(LectureSeuleAdmin):
    list_display = ("article", "emplacement", "quantite", "reserve", "seuil")
    list_select_related = ("article", "emplacement")


@admin.register(MouvementStock)
class MouvementStockAdmin(LectureSeuleAdmin):
    list_display = ("horodatage", "type", "article", "quantite", "source", "destination", "auteur")
    list_filter = ("type",)
    date_hierarchy = "horodatage"


@admin.register(Alerte)
class AlerteAdmin(LectureSeuleAdmin):
    list_display = ("creee_le", "stock", "libre_au_declenchement", "resolue_le")
    list_select_related = ("stock__article", "stock__emplacement")
