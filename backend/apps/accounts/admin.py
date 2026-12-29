"""Admin Django des comptes : consultation seulement.

Toute modification passe par l'API (services : audit, révocation des jetons).
"""

from __future__ import annotations

from typing import Any

from django.contrib import admin
from django.contrib.auth.models import Group
from django.http import HttpRequest
from django_otp.plugins.otp_totp.models import TOTPDevice
from rest_framework_simplejwt.token_blacklist.models import BlacklistedToken, OutstandingToken

from apps.accounts.models import ClientProfile, LivreurProfile, StaffProfile, User

# Admins tiers retirés : ils exposent des secrets (clé TOTP, jetons de
# rafraîchissement complets) ou des objets inutilisés (groupes).
for _modele in (TOTPDevice, OutstandingToken, BlacklistedToken, Group):
    if admin.site.is_registered(_modele):
        admin.site.unregister(_modele)


class LectureSeuleAdmin(admin.ModelAdmin):  # type: ignore[type-arg]
    def has_add_permission(self, request: HttpRequest, obj: Any = None) -> bool:
        return False

    def has_change_permission(self, request: HttpRequest, obj: Any = None) -> bool:
        return False

    def has_delete_permission(self, request: HttpRequest, obj: Any = None) -> bool:
        return False


@admin.register(User)
class UserAdmin(LectureSeuleAdmin):
    list_display = ("email", "prenom", "nom", "role", "is_active", "email_verifie", "last_login")
    list_filter = ("role", "is_active", "email_verifie")
    search_fields = ("email", "prenom", "nom", "telephone")
    exclude = ("password",)
    ordering = ("email",)


@admin.register(ClientProfile)
class ClientProfileAdmin(LectureSeuleAdmin):
    list_display = ("user", "type_client", "prepaiement_exige")
    list_filter = ("type_client", "prepaiement_exige")


@admin.register(LivreurProfile)
class LivreurProfileAdmin(LectureSeuleAdmin):
    list_display = ("matricule", "user", "statut", "refus_du_jour")
    list_filter = ("statut",)


@admin.register(StaffProfile)
class StaffProfileAdmin(LectureSeuleAdmin):
    list_display = ("user", "deux_facteurs_active_le")
