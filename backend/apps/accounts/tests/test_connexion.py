"""Connexion, anti-énumération, verrouillage progressif, double authentification."""

from __future__ import annotations

import time
from datetime import timedelta
from typing import Any
from unittest import mock

import pytest
from django.core import mail
from django.test import override_settings
from django.utils import timezone
from django_otp.plugins.otp_totp.models import TOTPDevice
from freezegun import freeze_time
from rest_framework.test import APIClient

from apps.accounts.jetons import ESSAIS_CHALLENGE_MAX, creer_challenge, revoquer_tous_les_jetons
from apps.accounts.models import CodeSecours, Role, StaffProfile, User
from apps.accounts.services import (
    ETAPE_2FA,
    ETAPE_ACTIVATION_2FA,
    _enregistrer_echec,
    _generer_codes_secours,
)
from apps.accounts.tests.factories import (
    MOT_DE_PASSE,
    AdminFactory,
    ClientFactory,
    GestionnaireFactory,
    LivreurFactory,
    activer_totp,
    code_totp,
)
from apps.audit.models import JournalAudit

pytestmark = pytest.mark.django_db

URL_LOGIN = "/api/v1/auth/login/"
URL_LOGIN_2FA = "/api/v1/auth/login/2fa/"
URL_SETUP = "/api/v1/auth/2fa/setup/"
URL_CONFIRM = "/api/v1/auth/2fa/confirm/"


def _connexion(api_client: APIClient, identifiant: str, mot_de_passe: str = MOT_DE_PASSE) -> Any:
    return api_client.post(
        URL_LOGIN, {"identifiant": identifiant, "mot_de_passe": mot_de_passe}, format="json"
    )


def _sans_request_id(corps: dict[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in corps.items() if k != "request_id"}


# --------------------------------------------------------------------------- connexion simple


def test_connexion_client_par_email(api_client: APIClient) -> None:
    client = ClientFactory(email="kofi@exemple.tg")
    reponse = _connexion(api_client, "  KOFI@exemple.tg ")

    assert reponse.status_code == 200
    corps = reponse.json()
    assert corps["statut"] == "CONNECTE"
    assert corps["access"]
    assert corps["refresh"]
    client.refresh_from_db()
    assert client.last_login is not None
    assert JournalAudit.objects.filter(action="CONNEXION", auteur=client).exists()


@pytest.mark.parametrize("saisie", ["90 11 22 33", "+228 90-11-22-33", "0022890112233"])
def test_connexion_livreur_par_telephone(api_client: APIClient, saisie: str) -> None:
    LivreurFactory(telephone="+22890112233")
    reponse = _connexion(api_client, saisie)
    assert reponse.status_code == 200
    assert reponse.json()["statut"] == "CONNECTE"


def test_pas_d_enumeration_compte_inconnu_ou_mauvais_mot_de_passe(api_client: APIClient) -> None:
    ClientFactory(email="kofi@exemple.tg")
    mauvais = _connexion(api_client, "kofi@exemple.tg", "Mauvais-Mot-2026!")
    inconnu = _connexion(api_client, "personne@exemple.tg", "Mauvais-Mot-2026!")
    illisible = _connexion(api_client, "n'importe quoi", "Mauvais-Mot-2026!")

    assert mauvais.status_code == inconnu.status_code == illisible.status_code == 401
    assert (
        _sans_request_id(mauvais.json())
        == _sans_request_id(inconnu.json())
        == _sans_request_id(illisible.json())
    )
    assert mauvais.json()["code"] == "IDENTIFIANTS_INVALIDES"


def test_compte_inconnu_subit_le_meme_cout_de_hachage(api_client: APIClient) -> None:
    with mock.patch("apps.accounts.services._hachage_factice") as factice:
        _connexion(api_client, "personne@exemple.tg")
    factice.assert_called_once()


@override_settings(AUTH_DUREE_MINIMALE_S=0.15)
def test_duree_de_reponse_minimale(api_client: APIClient) -> None:
    debut = time.monotonic()
    _connexion(api_client, "personne@exemple.tg")
    assert time.monotonic() - debut >= 0.15


def test_email_non_verifie_signale_seulement_avec_le_bon_mot_de_passe(
    api_client: APIClient,
) -> None:
    ClientFactory(email="kofi@exemple.tg", email_verifie=False)

    bon = _connexion(api_client, "kofi@exemple.tg")
    mauvais = _connexion(api_client, "kofi@exemple.tg", "Mauvais-Mot-2026!")

    assert bon.status_code == 403
    assert bon.json()["code"] == "EMAIL_NON_VERIFIE"
    assert mauvais.status_code == 401


@pytest.mark.parametrize("surcharge", [{"is_active": False}, {"role": Role.SYSTEME}])
def test_compte_inactif_ou_systeme_refuse(api_client: APIClient, surcharge: dict[str, Any]) -> None:
    ClientFactory(email="kofi@exemple.tg", **surcharge)
    reponse = _connexion(api_client, "kofi@exemple.tg")
    assert reponse.status_code == 401
    assert reponse.json()["code"] == "IDENTIFIANTS_INVALIDES"


def test_utilisateur_systeme_ne_peut_pas_se_connecter(api_client: APIClient) -> None:
    systeme = User.objects.get(role=Role.SYSTEME)
    assert systeme.is_active is False
    assert systeme.has_usable_password() is False
    assert _connexion(api_client, systeme.email).status_code == 401


# --------------------------------------------------------------------------- verrouillage


def test_verrouillage_progressif_apres_5_echecs(
    api_client: APIClient, django_capture_on_commit_callbacks: Any
) -> None:
    user = ClientFactory(email="kofi@exemple.tg")
    with django_capture_on_commit_callbacks(execute=True):
        for _ in range(5):
            _connexion(api_client, "kofi@exemple.tg", "Mauvais-Mot-2026!")

    user.refresh_from_db()
    assert user.echecs_connexion == 5
    assert user.est_verrouille()
    assert JournalAudit.objects.filter(action="COMPTE_VERROUILLE", auteur=user).count() == 1
    assert "temporairement verrouillé" in mail.outbox[-1].body
    # Même le bon mot de passe est refusé, avec le message générique.
    reponse = _connexion(api_client, "kofi@exemple.tg")
    assert reponse.status_code == 401
    assert reponse.json()["code"] == "IDENTIFIANTS_INVALIDES"

    with freeze_time(timezone.now() + timedelta(minutes=1, seconds=1)):
        # Après 1 min : un nouvel échec double la durée (2 min).
        _connexion(api_client, "kofi@exemple.tg", "Mauvais-Mot-2026!")
        user.refresh_from_db()
        assert user.verrouille_jusqua is not None
        assert user.verrouille_jusqua - timezone.now() > timedelta(seconds=110)


def test_verrouillage_plafonne_a_une_heure() -> None:
    user = ClientFactory(echecs_connexion=40)
    _enregistrer_echec(user, None)
    user.refresh_from_db()
    assert user.verrouille_jusqua is not None
    assert user.verrouille_jusqua - timezone.now() <= timedelta(hours=1)


def test_succes_remet_le_compteur_a_zero(api_client: APIClient) -> None:
    user = ClientFactory(email="kofi@exemple.tg")
    for _ in range(3):
        _connexion(api_client, "kofi@exemple.tg", "Mauvais-Mot-2026!")
    assert _connexion(api_client, "kofi@exemple.tg").status_code == 200
    user.refresh_from_db()
    assert (user.echecs_connexion, user.verrouille_jusqua) == (0, None)


# ---------------------------------------------------------------------- 2FA obligatoire (staff)


@pytest.mark.parametrize("fabrique", [GestionnaireFactory, AdminFactory])
def test_staff_sans_2fa_doit_l_activer_avant_tout_jeton(
    api_client: APIClient, fabrique: Any
) -> None:
    fabrique(email="staff@exemple.tg")
    corps = _connexion(api_client, "staff@exemple.tg").json()

    assert corps["statut"] == "DEUX_FACTEURS_A_ACTIVER"
    assert "access" not in corps
    assert "refresh" not in corps
    assert corps["jeton_challenge"]


def test_activation_2fa_au_premier_login_staff(api_client: APIClient) -> None:
    gestionnaire = GestionnaireFactory(email="staff@exemple.tg")
    challenge = _connexion(api_client, "staff@exemple.tg").json()["jeton_challenge"]

    config = api_client.post(URL_SETUP, {"jeton_challenge": challenge}, format="json")
    assert config.status_code == 200
    assert config.json()["otpauth_uri"].startswith("otpauth://totp/ESSIVIVI")
    appareil = TOTPDevice.objects.get(user=gestionnaire)
    assert appareil.confirmed is False

    reponse = api_client.post(
        URL_CONFIRM, {"jeton_challenge": challenge, "code": code_totp(appareil)}, format="json"
    )

    assert reponse.status_code == 200
    corps = reponse.json()
    assert corps["statut"] == "CONNECTE"
    assert corps["access"]
    assert len(corps["codes_secours"]) == 10
    assert len(set(corps["codes_secours"])) == 10
    assert CodeSecours.objects.filter(user=gestionnaire).count() == 10
    assert not CodeSecours.objects.filter(code_hash__in=corps["codes_secours"]).exists()  # hachés
    assert StaffProfile.objects.get(user=gestionnaire).deux_facteurs_active_le is not None
    assert JournalAudit.objects.filter(action="DEUX_FACTEURS_ACTIVE", auteur=gestionnaire).exists()
    # Le challenge est à usage unique.
    rejeu = api_client.post(URL_SETUP, {"jeton_challenge": challenge}, format="json")
    assert rejeu.status_code == 401


def test_activation_2fa_mauvais_code(api_client: APIClient) -> None:
    GestionnaireFactory(email="staff@exemple.tg")
    challenge = _connexion(api_client, "staff@exemple.tg").json()["jeton_challenge"]
    api_client.post(URL_SETUP, {"jeton_challenge": challenge}, format="json")

    reponse = api_client.post(
        URL_CONFIRM, {"jeton_challenge": challenge, "code": "000000"}, format="json"
    )
    assert reponse.status_code == 400
    assert reponse.json()["code"] == "CODE_INVALIDE"


def test_confirmation_sans_activation_en_cours(api_client: APIClient) -> None:
    gestionnaire = GestionnaireFactory()
    challenge = creer_challenge(gestionnaire, ETAPE_ACTIVATION_2FA)
    reponse = api_client.post(
        URL_CONFIRM, {"jeton_challenge": challenge, "code": "123456"}, format="json"
    )
    assert reponse.status_code == 409
    assert reponse.json()["code"] == "DEUX_FACTEURS_NON_ACTIVE"


def test_activation_impossible_si_2fa_deja_active(api_client: APIClient) -> None:
    gestionnaire = GestionnaireFactory()
    activer_totp(gestionnaire)
    challenge = creer_challenge(gestionnaire, ETAPE_ACTIVATION_2FA)
    reponse = api_client.post(URL_SETUP, {"jeton_challenge": challenge}, format="json")
    assert reponse.status_code == 409
    assert reponse.json()["code"] == "DEUX_FACTEURS_DEJA_ACTIVE"


# --------------------------------------------------------------------------- second facteur


@pytest.fixture
def staff_2fa(api_client: APIClient) -> tuple[User, Any, str]:
    admin = AdminFactory(email="admin@exemple.tg")
    appareil = activer_totp(admin)
    corps = _connexion(api_client, "admin@exemple.tg").json()
    assert corps["statut"] == "DEUX_FACTEURS_REQUIS"
    return admin, appareil, corps["jeton_challenge"]


def test_second_facteur_totp(api_client: APIClient, staff_2fa: tuple[User, Any, str]) -> None:
    admin, appareil, challenge = staff_2fa
    reponse = api_client.post(
        URL_LOGIN_2FA, {"jeton_challenge": challenge, "code": code_totp(appareil)}, format="json"
    )

    assert reponse.status_code == 200
    assert reponse.json()["statut"] == "CONNECTE"
    me = api_client.get("/api/v1/me/", HTTP_AUTHORIZATION=f"Bearer {reponse.json()['access']}")
    assert me.status_code == 200
    assert JournalAudit.objects.get(action="CONNEXION", auteur=admin).details == {"mfa": True}


def test_code_totp_non_rejouable(api_client: APIClient, staff_2fa: tuple[User, Any, str]) -> None:
    _, appareil, challenge = staff_2fa
    code = code_totp(appareil)
    assert (
        api_client.post(
            URL_LOGIN_2FA, {"jeton_challenge": challenge, "code": code}, format="json"
        ).status_code
        == 200
    )

    nouveau = _connexion(api_client, "admin@exemple.tg").json()["jeton_challenge"]
    rejeu = api_client.post(
        URL_LOGIN_2FA, {"jeton_challenge": nouveau, "code": code}, format="json"
    )
    assert rejeu.status_code == 400


def test_second_facteur_mauvais_code(
    api_client: APIClient, staff_2fa: tuple[User, Any, str]
) -> None:
    _, _, challenge = staff_2fa
    reponse = api_client.post(
        URL_LOGIN_2FA, {"jeton_challenge": challenge, "code": "000000"}, format="json"
    )
    assert reponse.status_code == 400
    assert reponse.json()["code"] == "CODE_INVALIDE"


def test_code_de_secours_a_usage_unique(
    api_client: APIClient, staff_2fa: tuple[User, Any, str]
) -> None:
    admin, _, challenge = staff_2fa
    code = _generer_codes_secours(admin)[0]

    reponse = api_client.post(
        URL_LOGIN_2FA, {"jeton_challenge": challenge, "code": code.lower()}, format="json"
    )
    assert reponse.status_code == 200
    assert JournalAudit.objects.get(action="CODE_SECOURS_UTILISE").details == {"restants": 9}

    nouveau = _connexion(api_client, "admin@exemple.tg").json()["jeton_challenge"]
    assert (
        api_client.post(
            URL_LOGIN_2FA, {"jeton_challenge": nouveau, "code": code}, format="json"
        ).status_code
        == 400
    )


def test_challenge_limite_a_5_essais(
    api_client: APIClient, staff_2fa: tuple[User, Any, str]
) -> None:
    _, appareil, challenge = staff_2fa
    for _ in range(ESSAIS_CHALLENGE_MAX - 1):
        api_client.post(
            URL_LOGIN_2FA, {"jeton_challenge": challenge, "code": "ABCD-EFGH"}, format="json"
        )
    api_client.post(
        URL_LOGIN_2FA, {"jeton_challenge": challenge, "code": "ABCD-EFGH"}, format="json"
    )

    reponse = api_client.post(
        URL_LOGIN_2FA, {"jeton_challenge": challenge, "code": code_totp(appareil)}, format="json"
    )
    assert reponse.status_code == 401
    assert reponse.json()["code"] == "JETON_INVALIDE"


@pytest.mark.parametrize("jeton", ["forge", "eyJ1IjoiMSJ9:abc:def"])
def test_challenge_forge_refuse(api_client: APIClient, jeton: str) -> None:
    reponse = api_client.post(
        URL_LOGIN_2FA, {"jeton_challenge": jeton, "code": "123456"}, format="json"
    )
    assert reponse.status_code == 401
    assert reponse.json()["code"] == "JETON_INVALIDE"


def test_challenge_expire_apres_5_minutes(
    api_client: APIClient, staff_2fa: tuple[User, Any, str]
) -> None:
    _, appareil, challenge = staff_2fa
    with freeze_time(timezone.now() + timedelta(minutes=5, seconds=1)):
        reponse = api_client.post(
            URL_LOGIN_2FA,
            {"jeton_challenge": challenge, "code": code_totp(appareil)},
            format="json",
        )
    assert reponse.status_code == 401


def test_challenge_d_activation_refuse_a_l_etape_de_verification(api_client: APIClient) -> None:
    gestionnaire = GestionnaireFactory()
    challenge = creer_challenge(gestionnaire, ETAPE_ACTIVATION_2FA)
    reponse = api_client.post(
        URL_LOGIN_2FA, {"jeton_challenge": challenge, "code": "123456"}, format="json"
    )
    assert reponse.status_code == 401


def test_challenge_invalide_apres_revocation(api_client: APIClient) -> None:
    admin = AdminFactory()
    appareil = activer_totp(admin)
    challenge = creer_challenge(admin, ETAPE_2FA)
    revoquer_tous_les_jetons(admin)  # ex. mot de passe réinitialisé entre-temps
    reponse = api_client.post(
        URL_LOGIN_2FA, {"jeton_challenge": challenge, "code": code_totp(appareil)}, format="json"
    )
    assert reponse.status_code == 401


def test_client_avec_2fa_optionnelle_activee(api_client: APIClient) -> None:
    client = ClientFactory(email="kofi@exemple.tg")
    activer_totp(client)
    assert _connexion(api_client, "kofi@exemple.tg").json()["statut"] == "DEUX_FACTEURS_REQUIS"
