"""Crée le magasin et un emplacement pour chaque livreur déjà enregistré."""

from typing import Any

from django.db import migrations


def creer(apps: Any, schema_editor: Any) -> None:
    emplacement = apps.get_model("inventory", "Emplacement")
    livreur = apps.get_model("accounts", "LivreurProfile")
    emplacement.objects.get_or_create(type="MAGASIN", defaults={"nom": "Magasin"})
    for profil in livreur.objects.all():
        emplacement.objects.get_or_create(
            livreur=profil, defaults={"type": "LIVREUR", "nom": f"Livreur {profil.matricule}"}
        )


class Migration(migrations.Migration):
    dependencies = [("inventory", "0002_mouvement_ajout_seul")]

    operations = [migrations.RunPython(creer, migrations.RunPython.noop)]
