"""Profil de développement local.

Raccourcis autorisés UNIQUEMENT ici (documentés dans CLAUDE.md) :
- DEBUG activable ;
- e-mails dans la console ou Mailpit ;
- logs lisibles en console ;
- documentation OpenAPI interactive activable (réservée aux admins).
"""

from config.settings.base import *

DEBUG = env.bool("DJANGO_DEBUG", default=True)
ALLOWED_HOSTS = env.list("DJANGO_ALLOWED_HOSTS", default=["localhost", "127.0.0.1"])
CORS_ALLOWED_ORIGINS = env.list("CORS_ALLOWED_ORIGINS", default=["http://localhost:3000"])
CSRF_TRUSTED_ORIGINS = env.list("CSRF_TRUSTED_ORIGINS", default=["http://localhost:3000"])
API_DOCS_ENABLED = env.bool("API_DOCS_ENABLED", default=True)

# Fichiers statiques servis depuis les apps, sans collectstatic.
WHITENOISE_USE_FINDERS = True
WHITENOISE_AUTOREFRESH = True
