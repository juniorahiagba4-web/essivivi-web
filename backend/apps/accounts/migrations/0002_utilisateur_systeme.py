"""Utilisateur technique ``systeme`` : auteur des actions automatiques (Q8).

Inactif, sans mot de passe utilisable : aucune connexion possible.
"""

from typing import Any

from django.contrib.auth.hashers import make_password
from django.db import migrations

EMAIL_SYSTEME = "systeme@essivivi.invalid"


def creer(apps: Any, schema_editor: Any) -> None:
    user_model = apps.get_model("accounts", "User")
    user_model.objects.get_or_create(
        email=EMAIL_SYSTEME,
        defaults={
            "prenom": "Système",
            "nom": "ESSIVIVI",
            "role": "SYSTEME",
            "is_active": False,
            "email_verifie": True,
            "password": make_password(None),  # mot de passe inutilisable
        },
    )


class Migration(migrations.Migration):
    dependencies = [("accounts", "0001_initial")]

    operations = [migrations.RunPython(creer, migrations.RunPython.noop)]
