"""Routes racine. Toute l'API est versionnée sous /api/v1/."""

from django.conf import settings
from django.contrib import admin
from django.urls import URLPattern, URLResolver, include, path
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView
from rest_framework.authentication import SessionAuthentication

from apps.accounts.permissions import EstAdminVerifieOTP
from apps.core.permissions import DocumentationActivee

# Documentation : session de l'admin Django (2FA vérifiée), jamais en production.
_docs = {
    "authentication_classes": [SessionAuthentication],
    "permission_classes": [DocumentationActivee, EstAdminVerifieOTP],
}

api_v1: list[URLPattern | URLResolver] = [
    path("", include("apps.core.urls")),
    path("", include("apps.accounts.api.urls")),
    path("", include("apps.audit.api.urls")),
    path("", include("apps.catalog.api.urls")),
    path("", include("apps.inventory.api.urls")),
    path("schema/", SpectacularAPIView.as_view(**_docs), name="schema"),
    path("docs/", SpectacularSwaggerView.as_view(url_name="schema", **_docs), name="docs"),
]

urlpatterns: list[URLPattern | URLResolver] = [
    path("api/v1/", include(api_v1)),
]

if settings.DJANGO_ADMIN_ENABLED and settings.DJANGO_ADMIN_URL:
    urlpatterns.append(path(settings.DJANGO_ADMIN_URL.strip("/") + "/", admin.site.urls))

handler404 = "apps.core.views.erreur_404"
handler500 = "apps.core.views.erreur_500"
