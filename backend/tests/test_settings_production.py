"""Le profil prod refuse de démarrer s'il est mal configuré."""

import importlib
import os
import subprocess
import sys
from pathlib import Path

import pytest

from config.settings.validation import (
    ConfigurationProductionInvalide,
    valider_environnement_production,
)

BACKEND = Path(__file__).resolve().parent.parent

ENV_VALIDE = {
    "DJANGO_SECRET_KEY": "k" * 64,
    "JWT_SIGNING_KEY": "j" * 64,
    "DJANGO_ALLOWED_HOSTS": "api.essivivi.tg",
    "DATABASE_URL": "postgres://u:p@db:5432/essivivi",
    "REDIS_URL": "redis://redis:6379/0",
    "CORS_ALLOWED_ORIGINS": "https://gestion.essivivi.tg",
    "CSRF_TRUSTED_ORIGINS": "https://gestion.essivivi.tg",
    "DJANGO_DEBUG": "false",
    "FRONTEND_URL": "https://gestion.essivivi.tg",
}


def test_configuration_valide_acceptee() -> None:
    valider_environnement_production(ENV_VALIDE)


@pytest.mark.parametrize(
    ("surcharge", "fragment"),
    [
        ({"DJANGO_SECRET_KEY": ""}, "DJANGO_SECRET_KEY"),
        ({"DATABASE_URL": ""}, "DATABASE_URL"),
        ({"DJANGO_DEBUG": "True"}, "DJANGO_DEBUG"),
        ({"DJANGO_SECRET_KEY": "court"}, "trop faible"),
        ({"DJANGO_SECRET_KEY": "dev-" + "x" * 60}, "trop faible"),
        ({"DJANGO_ALLOWED_HOSTS": "*"}, "'*'"),
        ({"CORS_ALLOWED_ORIGINS": "http://gestion.essivivi.tg"}, "https://"),
        ({"DJANGO_ADMIN_ENABLED": "true", "DJANGO_ADMIN_URL": "admin/"}, "DJANGO_ADMIN_URL"),
        ({"JWT_SIGNING_KEY": ""}, "JWT_SIGNING_KEY"),
        ({"JWT_SIGNING_KEY": "court"}, "JWT_SIGNING_KEY trop faible"),
        ({"JWT_SIGNING_KEY": "k" * 64}, "distincte"),
        ({"FRONTEND_URL": "http://gestion.essivivi.tg"}, "FRONTEND_URL"),
    ],
)
def test_configuration_dangereuse_refusee(surcharge: dict[str, str], fragment: str) -> None:
    with pytest.raises(ConfigurationProductionInvalide, match=fragment):
        valider_environnement_production({**ENV_VALIDE, **surcharge})


def test_admin_active_avec_url_aleatoire_acceptee() -> None:
    valider_environnement_production(
        {**ENV_VALIDE, "DJANGO_ADMIN_ENABLED": "1", "DJANGO_ADMIN_URL": "g-7f3a9c1e5b2d4a60/"}
    )


def test_demarrage_prod_refuse_si_debug_actif() -> None:
    """Chargement réel du module de settings prod dans un processus séparé."""
    env = {k: v for k, v in os.environ.items() if not k.startswith(("DJANGO_", "DATABASE", "CORS"))}
    # Encodage explicite : sous Windows, l'enfant et le parent n'utilisent pas
    # le même encodage par défaut (cp1252 vs UTF-8) et les accents se corrompent.
    env.update(
        {
            **ENV_VALIDE,
            "DJANGO_DEBUG": "true",
            "DJANGO_SETTINGS_MODULE": "",
            "PYTHONIOENCODING": "utf-8",
        }
    )
    resultat = subprocess.run(
        [sys.executable, "-c", "import config.settings.prod"],
        cwd=BACKEND,
        env=env,
        capture_output=True,
        encoding="utf-8",
        check=False,
    )
    assert resultat.returncode != 0
    assert "DJANGO_DEBUG doit être faux" in resultat.stderr


def test_argon2_est_le_hacheur_principal_hors_tests() -> None:
    base = importlib.import_module("config.settings.base")
    assert base.PASSWORD_HASHERS[0].endswith("Argon2PasswordHasher")
