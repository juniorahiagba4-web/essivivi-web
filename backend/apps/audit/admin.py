from __future__ import annotations

from django.contrib import admin

from apps.accounts.admin import LectureSeuleAdmin
from apps.audit.models import JournalAudit


@admin.register(JournalAudit)
class JournalAuditAdmin(LectureSeuleAdmin):
    list_display = ("horodatage", "action", "entite", "entite_id", "auteur", "adresse_ip")
    list_filter = ("action", "entite")
    search_fields = ("entite_id", "request_id")
    date_hierarchy = "horodatage"
