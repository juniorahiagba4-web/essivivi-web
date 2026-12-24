"""Profil de production : sécurisé par défaut, démarrage refusé si mal configuré."""

import os

from config.settings.validation import valider_environnement_production

valider_environnement_production(os.environ)

from config.settings.base import *  # noqa: E402

DEBUG = False

# HTTPS partout (le reverse proxy termine TLS et transmet X-Forwarded-Proto).
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
SECURE_SSL_REDIRECT = True
SECURE_HSTS_SECONDS = 63_072_000  # 2 ans
SECURE_HSTS_INCLUDE_SUBDOMAINS = True
SECURE_HSTS_PRELOAD = True
SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True
SESSION_COOKIE_NAME = "__Host-sessionid"
CSRF_COOKIE_NAME = "__Host-csrftoken"
SECURE_REDIRECT_EXEMPT = [r"^api/v1/health/live$"]

STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},  # S3 en phase 6
    "staticfiles": {"BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage"},
}

API_DOCS_ENABLED = False
DJANGO_ADMIN_ENABLED = env.bool("DJANGO_ADMIN_ENABLED", default=False)
