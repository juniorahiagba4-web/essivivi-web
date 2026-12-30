"""Settings communs à tous les environnements.

Toute valeur sensible ou dépendante de l'environnement vient d'une variable
d'environnement (voir ``.env.example`` à la racine du dépôt).
"""

from __future__ import annotations

from datetime import timedelta
from pathlib import Path
from typing import Any

import environ

from apps.core.logging import configurer_structlog, formatter_structlog

BASE_DIR = Path(__file__).resolve().parent.parent.parent

env = environ.Env()
# Le fichier .env (racine du dépôt) n'est lu qu'en local ; en production les
# variables viennent de l'orchestrateur.
_fichier_env = BASE_DIR.parent / ".env"
if _fichier_env.is_file():
    env.read_env(str(_fichier_env), overwrite=False)

# --------------------------------------------------------------------------- noyau
SECRET_KEY: str = env("DJANGO_SECRET_KEY")
DEBUG: bool = env.bool("DJANGO_DEBUG", default=False)
ALLOWED_HOSTS: list[str] = env.list("DJANGO_ALLOWED_HOSTS", default=[])

INSTALLED_APPS = [
    # Admin Django avec 2FA obligatoire (remplace django.contrib.admin).
    "apps.accounts.admin_config.AdminEssiviviConfig",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    # Tiers
    "corsheaders",
    "rest_framework",
    "django_filters",
    "drf_spectacular",
    "drf_spectacular_sidecar",
    "rest_framework_simplejwt.token_blacklist",
    "django_otp",
    "django_otp.plugins.otp_totp",
    # Projet
    "apps.core",
    "apps.accounts",
    "apps.audit",
    "apps.catalog",
    "apps.inventory",
]

AUTH_USER_MODEL = "accounts.User"

MIDDLEWARE = [
    "apps.core.middleware.RequestIDMiddleware",
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "apps.core.middleware.SecurityHeadersMiddleware",
    "corsheaders.middleware.CorsMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django_otp.middleware.OTPMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"
ASGI_APPLICATION = "config.asgi.application"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

# --------------------------------------------------------------------------- données
DATABASES: dict[str, dict[str, Any]] = {"default": env.db("DATABASE_URL")}
DATABASES["default"].setdefault("OPTIONS", {})
# Aucune requête ne doit bloquer un worker indéfiniment.
DATABASES["default"]["OPTIONS"].setdefault("options", "-c statement_timeout=15000")
DATABASES["default"]["CONN_MAX_AGE"] = env.int("DATABASE_CONN_MAX_AGE", default=60)
DATABASES["default"]["CONN_HEALTH_CHECKS"] = True
# Les transactions sont portées par la couche de services, pas par la requête.
DATABASES["default"]["ATOMIC_REQUESTS"] = False

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

REDIS_URL: str = env("REDIS_URL", default="redis://localhost:6379/0")

CACHES: dict[str, dict[str, Any]] = {
    "default": {
        "BACKEND": "django.core.cache.backends.redis.RedisCache",
        "LOCATION": REDIS_URL,
        "TIMEOUT": 300,
        "KEY_PREFIX": "essivivi",
    }
}

# --------------------------------------------------------------------------- mots de passe
PASSWORD_HASHERS = [
    "django.contrib.auth.hashers.Argon2PasswordHasher",
    "django.contrib.auth.hashers.PBKDF2PasswordHasher",
    "django.contrib.auth.hashers.ScryptPasswordHasher",
]

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {
        "NAME": "django.contrib.auth.password_validation.MinimumLengthValidator",
        "OPTIONS": {"min_length": 12},
    },
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
    {"NAME": "apps.accounts.validators.ComplexiteMotDePasseValidator"},
]

# --------------------------------------------------------------------------- i18n / temps
LANGUAGE_CODE = "fr"
TIME_ZONE = "Africa/Lome"  # affichage ; stockage toujours en UTC
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"

# --------------------------------------------------------------------------- sécurité
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Strict"
CSRF_COOKIE_HTTPONLY = True
CSRF_COOKIE_SAMESITE = "Strict"
CSRF_TRUSTED_ORIGINS: list[str] = env.list("CSRF_TRUSTED_ORIGINS", default=[])
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = "strict-origin-when-cross-origin"
SECURE_CROSS_ORIGIN_OPENER_POLICY = "same-origin"
X_FRAME_OPTIONS = "DENY"

# CORS : liste blanche stricte (front Web uniquement ; le mobile n'en a pas besoin).
CORS_ALLOWED_ORIGINS: list[str] = env.list("CORS_ALLOWED_ORIGINS", default=[])
CORS_ALLOW_CREDENTIALS = False
CORS_URLS_REGEX = r"^/api/.*$"

# Admin Django : URL non devinable, désactivable.
DJANGO_ADMIN_ENABLED: bool = env.bool("DJANGO_ADMIN_ENABLED", default=False)
DJANGO_ADMIN_URL: str = env("DJANGO_ADMIN_URL", default="")

# Documentation OpenAPI interactive : jamais en production.
API_DOCS_ENABLED: bool = env.bool("API_DOCS_ENABLED", default=False)

# --------------------------------------------------------------------------- DRF
REST_FRAMEWORK: dict[str, Any] = {
    "DEFAULT_AUTHENTICATION_CLASSES": ["apps.accounts.authentication.AuthentificationJWT"],
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAuthenticated"],
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"],
    "DEFAULT_PARSER_CLASSES": ["rest_framework.parsers.JSONParser"],
    "DEFAULT_PAGINATION_CLASS": "apps.core.pagination.PaginationStandard",
    "PAGE_SIZE": 20,
    "DEFAULT_FILTER_BACKENDS": ["django_filters.rest_framework.DjangoFilterBackend"],
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
    "EXCEPTION_HANDLER": "apps.core.exceptions.gestionnaire_problem_details",
    "DEFAULT_THROTTLE_CLASSES": [
        "rest_framework.throttling.AnonRateThrottle",
        "rest_framework.throttling.UserRateThrottle",
    ],
    "DEFAULT_THROTTLE_RATES": {
        "anon": env("THROTTLE_ANON", default="60/min"),
        "user": env("THROTTLE_USER", default="600/min"),
        # Routes d'authentification : par IP et par compte visé (empreinte de l'identifiant).
        "auth": env("THROTTLE_AUTH", default="20/min"),
        "auth_compte": env("THROTTLE_AUTH_COMPTE", default="10/h"),
    },
    "NUM_PROXIES": env.int("NUM_PROXIES", default=0),
}

# --------------------------------------------------------------------------- authentification
SIMPLE_JWT: dict[str, Any] = {
    "ACCESS_TOKEN_LIFETIME": timedelta(minutes=10),
    "REFRESH_TOKEN_LIFETIME": timedelta(days=7),
    "ROTATE_REFRESH_TOKENS": True,
    "BLACKLIST_AFTER_ROTATION": True,
    "UPDATE_LAST_LOGIN": False,
    "ALGORITHM": "HS256",
    # Clé dédiée, distincte de SECRET_KEY (rotation indépendante).
    "SIGNING_KEY": env("JWT_SIGNING_KEY"),
    "ISSUER": "essivivi",
    "AUDIENCE": "essivivi-api",
    "AUTH_HEADER_TYPES": ("Bearer",),
    "USER_ID_FIELD": "id",
    "USER_ID_CLAIM": "user_id",
}
# Durée maximale d'une session, rafraîchissements compris (réauthentification ensuite).
SESSION_DUREE_ABSOLUE = timedelta(days=env.int("SESSION_DUREE_ABSOLUE_JOURS", default=30))
# Verrouillage progressif : 5 échecs → 1 min, puis doublé à chaque échec, plafonné à 1 h.
AUTH_SEUIL_VERROUILLAGE = 5
AUTH_VERROUILLAGE_BASE_S = 60
AUTH_VERROUILLAGE_MAX_S = 3600
# Durée minimale des réponses des routes anonymes sensibles (anti-énumération).
AUTH_DUREE_MINIMALE_S: float = env.float("AUTH_DUREE_MINIMALE_S", default=0.4)
OTP_TOTP_ISSUER = "ESSIVIVI"
# URL du front, pour les liens envoyés par e-mail (activation, réinitialisation).
FRONTEND_URL: str = env("FRONTEND_URL", default="http://localhost:3000")

SPECTACULAR_SETTINGS: dict[str, Any] = {
    "TITLE": "API ESSIVIVI",
    "DESCRIPTION": "API unique de la plateforme ESSIVIVI (Web et mobile).",
    "VERSION": "1.0.0",
    "SERVE_INCLUDE_SCHEMA": False,
    "SCHEMA_PATH_PREFIX": r"/api/v1",
    "COMPONENT_SPLIT_REQUEST": True,
    # Ressources Swagger servies localement (aucun CDN, compatible CSP stricte).
    "SWAGGER_UI_DIST": "SIDECAR",
    "SWAGGER_UI_FAVICON_HREF": "SIDECAR",
    "REDOC_DIST": "SIDECAR",
    "ENUM_NAME_OVERRIDES": {
        "RoleEnum": "apps.accounts.models.Role",
        "RoleCreableEnum": "apps.accounts.models.CHOIX_ROLES_CREABLES",
        "RoleStaffEnum": "apps.accounts.models.CHOIX_ROLES_STAFF",
        "TypeArticleEnum": "apps.catalog.models.TypeArticle",
        "TypeEmplacementEnum": "apps.inventory.models.TypeEmplacement",
        "TypeMouvementEnum": "apps.inventory.models.TypeMouvement",
        "TypeMouvementManuelEnum": "apps.inventory.models.CHOIX_TYPES_MANUELS",
        "TypeAlerteEnum": "apps.inventory.models.TypeAlerte",
    },
}

# --------------------------------------------------------------------------- Celery
CELERY_BROKER_URL: str = env("CELERY_BROKER_URL", default=REDIS_URL)
CELERY_RESULT_BACKEND: str | None = None
CELERY_TIMEZONE = TIME_ZONE
CELERY_ENABLE_UTC = True
CELERY_TASK_ACKS_LATE = True
CELERY_TASK_REJECT_ON_WORKER_LOST = True
CELERY_TASK_TIME_LIMIT = 300
CELERY_TASK_SOFT_TIME_LIMIT = 240
CELERY_WORKER_PREFETCH_MULTIPLIER = 1
CELERY_BROKER_CONNECTION_RETRY_ON_STARTUP = True
CELERY_BEAT_SCHEDULE: dict[str, Any] = {
    "purger-secrets-expires": {
        "task": "apps.accounts.tasks.purger_secrets_expires",
        "schedule": timedelta(hours=24),
    },
}

# --------------------------------------------------------------------------- Channels
CHANNEL_LAYERS: dict[str, Any] = {
    "default": {
        "BACKEND": "channels_redis.core.RedisChannelLayer",
        "CONFIG": {"hosts": [REDIS_URL]},
    }
}

# --------------------------------------------------------------------------- e-mail
_email = env.email("EMAIL_URL", default="consolemail://")
EMAIL_BACKEND: str = _email["EMAIL_BACKEND"]
EMAIL_HOST: str = _email.get("EMAIL_HOST", "")
EMAIL_PORT: int = int(_email.get("EMAIL_PORT") or 25)
EMAIL_HOST_USER: str = _email.get("EMAIL_HOST_USER", "")
EMAIL_HOST_PASSWORD: str = _email.get("EMAIL_HOST_PASSWORD", "")
EMAIL_USE_TLS: bool = bool(_email.get("EMAIL_USE_TLS", False))
EMAIL_USE_SSL: bool = bool(_email.get("EMAIL_USE_SSL", False))
EMAIL_TIMEOUT = 10
DEFAULT_FROM_EMAIL: str = env("DEFAULT_FROM_EMAIL", default="ESSIVIVI <no-reply@essivivi.local>")

# --------------------------------------------------------------------------- journaux
LOG_LEVEL: str = env("LOG_LEVEL", default="INFO")
LOG_JSON: bool = env.bool("LOG_JSON", default=True)
configurer_structlog()

LOGGING: dict[str, Any] = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {
        "structlog": formatter_structlog(json=LOG_JSON),
    },
    "handlers": {
        "console": {"class": "logging.StreamHandler", "formatter": "structlog"},
    },
    "root": {"handlers": ["console"], "level": LOG_LEVEL},
    "loggers": {
        "django.request": {"level": "WARNING"},
        "django.db.backends": {"level": "WARNING"},
    },
}
