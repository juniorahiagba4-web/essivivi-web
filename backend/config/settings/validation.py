"""Validation de la configuration de production.

Fonction pure (sans import Django) pour pouvoir la tester isolément : le profil
``prod`` l'appelle au chargement et le démarrage échoue si elle lève.
"""

from __future__ import annotations

from collections.abc import Mapping

VARIABLES_CRITIQUES: tuple[str, ...] = (
    "DJANGO_SECRET_KEY",
    "JWT_SIGNING_KEY",
    "DJANGO_ALLOWED_HOSTS",
    "DATABASE_URL",
    "REDIS_URL",
    "CORS_ALLOWED_ORIGINS",
    "CSRF_TRUSTED_ORIGINS",
    "FRONTEND_URL",
)

LONGUEUR_MIN_SECRET = 50
LONGUEUR_MIN_URL_ADMIN = 16
VALEURS_VRAIES = frozenset({"1", "true", "yes", "on"})


class ConfigurationProductionInvalide(RuntimeError):
    """Levée quand la configuration interdit un démarrage en production."""


def valider_environnement_production(env: Mapping[str, str]) -> None:
    """Refuse toute configuration de production dangereuse ou incomplète."""
    erreurs: list[str] = []

    manquantes = [nom for nom in VARIABLES_CRITIQUES if not env.get(nom, "").strip()]
    if manquantes:
        erreurs.append(f"variables critiques manquantes : {', '.join(manquantes)}")

    if env.get("DJANGO_DEBUG", "").strip().lower() in VALEURS_VRAIES:
        erreurs.append("DJANGO_DEBUG doit être faux en production")

    for nom in ("DJANGO_SECRET_KEY", "JWT_SIGNING_KEY"):
        secret = env.get(nom, "")
        if secret and (
            len(secret) < LONGUEUR_MIN_SECRET or secret.startswith(("dev-", "change-me", "test-"))
        ):
            erreurs.append(
                f"{nom} trop faible (au moins {LONGUEUR_MIN_SECRET} caractères aléatoires)"
            )
    if env.get("JWT_SIGNING_KEY") and env.get("JWT_SIGNING_KEY") == env.get("DJANGO_SECRET_KEY"):
        erreurs.append("JWT_SIGNING_KEY doit être distincte de DJANGO_SECRET_KEY")

    hotes = env.get("DJANGO_ALLOWED_HOSTS", "")
    if "*" in hotes.split(","):
        erreurs.append("DJANGO_ALLOWED_HOSTS ne doit pas contenir '*'")

    for nom in ("CORS_ALLOWED_ORIGINS", "CSRF_TRUSTED_ORIGINS"):
        origines = [o.strip() for o in env.get(nom, "").split(",") if o.strip()]
        if any(not o.startswith("https://") for o in origines):
            erreurs.append(f"{nom} n'accepte que des origines https://")
    front = env.get("FRONTEND_URL", "").strip()
    if front and not front.startswith("https://"):
        erreurs.append("FRONTEND_URL doit être en https://")

    if env.get("DJANGO_ADMIN_ENABLED", "").strip().lower() in VALEURS_VRAIES:
        chemin = env.get("DJANGO_ADMIN_URL", "").strip("/")
        if len(chemin) < LONGUEUR_MIN_URL_ADMIN or chemin in {"admin", "django-admin"}:
            erreurs.append(
                f"DJANGO_ADMIN_URL doit être un chemin aléatoire d'au moins "
                f"{LONGUEUR_MIN_URL_ADMIN} caractères"
            )

    if erreurs:
        raise ConfigurationProductionInvalide("; ".join(erreurs))
