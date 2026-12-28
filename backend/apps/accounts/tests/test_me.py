"""Profil de l'utilisateur connecté et double authentification optionnelle."""

from __future__ import annotations

from datetime import timedelta
from typing import Any

import pytest
from django.utils import timezone
from django_otp.plugins.otp_totp.models import TOTPDevice
from freezegun import freeze_time
from rest_framework.test import APIClient

from apps.accounts.models import CodeSecours, Role
from apps.accounts.services import _generer_codes_secours
from apps.accounts.tests.factories import (
    MOT_DE_PASSE,
    ClientFactory,
    GestionnaireFactory,
    LivreurFactory,
    activer_totp,
    code_totp,
)
from apps.audit.models import JournalAudit

pytestmark = pytest.mark.django_db

URL_ME = "/api/v1/me/"


def test_me_exige_une_authentification(api_client: APIClient) -> None:
    reponse = api_client.get(URL_ME)
    assert reponse.status_code == 401
    assert reponse.json()["code"] == "NON_AUTHENTIFIE"


def test_me_client_expose_son_profil_client(client_de: Any) -> None:
    client = ClientFactory(profil__adresse_defaut="Agoè", profil__prepaiement_exige=True)
    corps = client_de(client).get(URL_ME).json()

    assert corps["role"] == Role.CLIENT
    assert corps["profil_client"]["adresse_defaut"] == "Agoè"
    assert corps["profil_client"]["prepaiement_exige"] is True
    assert "profil_livreur" not in corps
    assert "password" not in corps
    assert "version_jetons" not in corps


def test_me_livreur_expose_son_profil_livreur(client_de: Any) -> None:
    livreur = LivreurFactory(profil__matricule="LIV-0042")
    corps = client_de(livreur).get(URL_ME).json()
    assert corps["profil_livreur"] == {"matricule": "LIV-0042", "statut": "HORS_SERVICE"}
    assert "profil_client" not in corps


def test_me_modification_du_profil(client_de: Any) -> None:
    client = ClientFactory()
    reponse = client_de(client).patch(
        URL_ME,
        {
            "prenom": "Yawa",
            "telephone": "91 00 00 01",
            "profil_client": {"adresse_defaut": "Tokoin", "latitude": "6.15"},
        },
        format="json",
    )

    assert reponse.status_code == 200
    corps = reponse.json()
    assert corps["prenom"] == "Yawa"
    assert corps["telephone"] == "+22891000001"
    assert corps["profil_client"]["adresse_defaut"] == "Tokoin"
    assert corps["profil_client"]["latitude"] == "6.150000"
    assert JournalAudit.objects.get(action="PROFIL_MODIFIE", auteur=client).details == {
        "champs": ["prenom", "telephone", "adresse_defaut", "latitude"]
    }


def test_me_champs_sensibles_non_modifiables(client_de: Any) -> None:
    """Assignation de masse : rôle, e-mail, vérification, prépaiement restent inchangés."""
    client = ClientFactory(email="kofi@exemple.tg")
    client_de(client).patch(
        URL_ME,
        {
            "role": "ADMIN",
            "email": "pirate@exemple.tg",
            "email_verifie": False,
            "profil_client": {"prepaiement_exige": True},
        },
        format="json",
    )
    client.refresh_from_db()
    assert (client.role, client.email, client.email_verifie) == (
        Role.CLIENT,
        "kofi@exemple.tg",
        True,
    )
    assert client.profil_client.prepaiement_exige is False


def test_me_telephone_deja_utilise(client_de: Any) -> None:
    ClientFactory(telephone="+22891000001")
    reponse = client_de(ClientFactory()).patch(URL_ME, {"telephone": "91000001"}, format="json")
    assert reponse.status_code == 400
    assert reponse.json()["errors"][0]["champ"] == "telephone"


def test_me_livreur_ne_modifie_pas_un_profil_client(client_de: Any) -> None:
    livreur = LivreurFactory()
    reponse = client_de(livreur).patch(
        URL_ME, {"profil_client": {"adresse_defaut": "X"}}, format="json"
    )
    assert reponse.status_code == 200
    assert "profil_client" not in reponse.json()


# --------------------------------------------------------------------------- 2FA optionnelle


def test_client_active_puis_desactive_la_2fa(client_de: Any) -> None:
    client = ClientFactory()
    api = client_de(client)

    config = api.post("/api/v1/me/2fa/setup/")
    assert config.status_code == 200
    appareil = TOTPDevice.objects.get(user=client)
    confirmation = api.post("/api/v1/me/2fa/confirm/", {"code": code_totp(appareil)}, format="json")
    assert confirmation.status_code == 200
    assert len(confirmation.json()["codes_secours"]) == 10
    assert api.get(URL_ME).json()["deux_facteurs_actif"] is True

    with freeze_time(timezone.now() + timedelta(seconds=31)):  # code TOTP suivant
        desactivation = api.post(
            "/api/v1/me/2fa/disable/",
            {"mot_de_passe": MOT_DE_PASSE, "code": code_totp(appareil)},
            format="json",
        )
    assert desactivation.status_code == 204
    assert not TOTPDevice.objects.filter(user=client).exists()
    assert not CodeSecours.objects.filter(user=client).exists()
    assert JournalAudit.objects.filter(action="DEUX_FACTEURS_DESACTIVE").exists()


def test_desactivation_exige_mot_de_passe_et_code(client_de: Any) -> None:
    client = ClientFactory()
    appareil = activer_totp(client)
    reponse = client_de(client).post(
        "/api/v1/me/2fa/disable/",
        {"mot_de_passe": "Faux-Mot-2026!", "code": code_totp(appareil)},
        format="json",
    )
    assert reponse.status_code == 400
    assert TOTPDevice.objects.filter(user=client).exists()


def test_desactivation_sans_2fa_active(client_de: Any) -> None:
    reponse = client_de(ClientFactory()).post(
        "/api/v1/me/2fa/disable/", {"mot_de_passe": MOT_DE_PASSE, "code": "123456"}, format="json"
    )
    assert reponse.status_code == 409


def test_staff_ne_peut_pas_desactiver_la_2fa(client_de: Any) -> None:
    gestionnaire = GestionnaireFactory()
    appareil = activer_totp(gestionnaire)
    reponse = client_de(gestionnaire).post(
        "/api/v1/me/2fa/disable/",
        {"mot_de_passe": MOT_DE_PASSE, "code": code_totp(appareil)},
        format="json",
    )
    assert reponse.status_code == 403
    assert reponse.json()["code"] == "DEUX_FACTEURS_OBLIGATOIRE"


def test_regeneration_des_codes_de_secours(client_de: Any) -> None:
    client = ClientFactory()
    appareil = activer_totp(client)
    anciens = _generer_codes_secours(client)
    api = client_de(client)

    refus = api.post("/api/v1/me/2fa/backup-codes/", {"code": "000000"}, format="json")
    assert refus.status_code == 400

    # django-otp impose un délai croissant après un échec (1 s, 2 s, 4 s…).
    with freeze_time(timezone.now() + timedelta(seconds=2)):
        reponse = api.post(
            "/api/v1/me/2fa/backup-codes/", {"code": code_totp(appareil)}, format="json"
        )
    assert reponse.status_code == 200
    nouveaux = reponse.json()["codes_secours"]
    assert len(nouveaux) == 10
    assert set(nouveaux).isdisjoint(anciens)
    assert CodeSecours.objects.filter(user=client).count() == 10


def test_regeneration_sans_2fa_active(client_de: Any) -> None:
    reponse = client_de(ClientFactory()).post(
        "/api/v1/me/2fa/backup-codes/", {"code": "123456"}, format="json"
    )
    assert reponse.status_code == 409


def test_setup_2fa_deja_active(client_de: Any) -> None:
    client = ClientFactory()
    activer_totp(client)
    assert client_de(client).post("/api/v1/me/2fa/setup/").status_code == 409
