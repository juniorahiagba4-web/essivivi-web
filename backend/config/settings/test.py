"""Profil de test : rapide, déterministe, sans service externe hormis PostgreSQL.

PostgreSQL reste obligatoire (contraintes, triggers, verrous de ligne).
Redis, Celery et Channels sont remplacés par des équivalents en mémoire.
"""

import os

os.environ.setdefault(
    "DJANGO_SECRET_KEY", "test-secret-key-not-for-any-real-environment-0123456789"
)
os.environ.setdefault("JWT_SIGNING_KEY", "test-jwt-signing-key-not-for-any-real-environment-987")
# DATABASE_URL : lue dans .env en local, dans l'environnement en CI.

from config.settings.base import *

DEBUG = False
ALLOWED_HOSTS = ["testserver", "localhost"]
CORS_ALLOWED_ORIGINS = ["http://localhost:3000"]
CSRF_TRUSTED_ORIGINS = ["http://localhost:3000"]

# Hachage rapide pour la vitesse des tests UNIQUEMENT ; un test vérifie que
# les profils dev/prod utilisent bien Argon2 en premier.
PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]

CACHES = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}}
CHANNEL_LAYERS = {"default": {"BACKEND": "channels.layers.InMemoryChannelLayer"}}
CELERY_TASK_ALWAYS_EAGER = True
CELERY_TASK_EAGER_PROPAGATES = True
EMAIL_BACKEND = "django.core.mail.backends.locmem.EmailBackend"

API_DOCS_ENABLED = True
DJANGO_ADMIN_ENABLED = True
DJANGO_ADMIN_URL = "gestion-test-8f3a/"

# Pas de plancher de durée de réponse : les tests resteraient lents sans rien prouver.
AUTH_DUREE_MINIMALE_S = 0.0
FRONTEND_URL = "https://front.test"

LOGGING["root"]["level"] = "WARNING"

# Fichiers statiques servis depuis les apps, sans collectstatic.
WHITENOISE_USE_FINDERS = True
WHITENOISE_AUTOREFRESH = True
