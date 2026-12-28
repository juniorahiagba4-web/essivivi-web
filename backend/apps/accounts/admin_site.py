"""Site d'admin Django : rôle ADMIN actif ET second facteur vérifié."""

from __future__ import annotations

from django.http import HttpRequest
from django_otp.admin import OTPAdminSite


class SiteAdminEssivivi(OTPAdminSite):  # type: ignore[misc]
    site_header = "ESSIVIVI — administration technique"
    site_title = "ESSIVIVI"
    index_title = "Administration"

    def has_permission(self, request: HttpRequest) -> bool:
        user = request.user
        verifie = getattr(user, "is_verified", None)
        return bool(
            user.is_active and getattr(user, "est_admin", False) and callable(verifie) and verifie()
        )
