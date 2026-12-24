"""Routes racine. Toute l'API est versionnée sous /api/v1/."""

from django.conf import settings
from django.contrib import admin
from django.urls import URLPattern, URLResolver, include, path
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView
from rest_framework.permissions import IsAdminUser

from apps.core.permissions import DocumentationActivee

_docs_permissions = [DocumentationActivee, IsAdminUser]

api_v1: list[URLPattern | URLResolver] = [
    path("", include("apps.core.urls")),
    path(
        "schema/",
        SpectacularAPIView.as_view(permission_classes=_docs_permissions),
        name="schema",
    ),
    path(
        "docs/",
        SpectacularSwaggerView.as_view(url_name="schema", permission_classes=_docs_permissions),
        name="docs",
    ),
]

urlpatterns: list[URLPattern | URLResolver] = [
    path("api/v1/", include(api_v1)),
]

if settings.DJANGO_ADMIN_ENABLED and settings.DJANGO_ADMIN_URL:
    urlpatterns.append(path(settings.DJANGO_ADMIN_URL.strip("/") + "/", admin.site.urls))

handler404 = "apps.core.views.erreur_404"
handler500 = "apps.core.views.erreur_500"
