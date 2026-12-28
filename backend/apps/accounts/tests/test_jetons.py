"""JWT : durée de vie, rotation, réutilisation, révocation, session absolue, 2FA staff."""

from __future__ import annotations

import time
from datetime import timedelta
from typing import Any

import pytest
from django.utils import timezone
from freezegun import freeze_time
from rest_framework.test import APIClient

from apps.accounts.jetons import emettre_jetons, revoquer_tous_les_jetons
from apps.accounts.models import User
from apps.accounts.tests.factories import MOT_DE_PASSE, ClientFactory, GestionnaireFactory
from apps.audit.models import JournalAudit

pytestmark = pytest.mark.django_db

URL_ME = "/api/v1/me/"
URL_REFRESH = "/api/v1/auth/token/refresh/"


def _me(api_client: APIClient, acces: str) -> Any:
    return api_client.get(URL_ME, HTTP_AUTHORIZATION=f"Bearer {acces}")


def _rafraichir(api_client: APIClient, refresh: str) -> Any:
    return api_client.post(URL_REFRESH, {"refresh": refresh}, format="json")


@pytest.fixture
def client_connecte() -> tuple[User, dict[str, str]]:
    user = ClientFactory()
    return user, emettre_jetons(user, mfa=False)


def test_jeton_d_acces_valable_10_minutes(
    api_client: APIClient, client_connecte: tuple[User, dict[str, str]]
) -> None:
    _, jetons = client_connecte
    assert _me(api_client, jetons["access"]).status_code == 200
    with freeze_time(timezone.now() + timedelta(minutes=10, seconds=1)):
        reponse = _me(api_client, jetons["access"])
    assert reponse.status_code == 401
    assert reponse.json()["code"] == "NON_AUTHENTIFIE"
    assert reponse.headers["WWW-Authenticate"].startswith("Bearer")


def test_rafraichissement_valable_7_jours(
    api_client: APIClient, client_connecte: tuple[User, dict[str, str]]
) -> None:
    _, jetons = client_connecte
    with freeze_time(timezone.now() + timedelta(days=7, seconds=1)):
        assert _rafraichir(api_client, jetons["refresh"]).status_code == 401


def test_rotation_du_jeton_de_rafraichissement(
    api_client: APIClient, client_connecte: tuple[User, dict[str, str]]
) -> None:
    _, jetons = client_connecte
    reponse = _rafraichir(api_client, jetons["refresh"])

    assert reponse.status_code == 200
    nouveaux = reponse.json()
    assert nouveaux["refresh"] != jetons["refresh"]
    assert _me(api_client, nouveaux["access"]).status_code == 200


def test_reutilisation_d_un_jeton_tourne_revoque_toute_la_session(
    api_client: APIClient, client_connecte: tuple[User, dict[str, str]]
) -> None:
    user, jetons = client_connecte
    nouveaux = _rafraichir(api_client, jetons["refresh"]).json()

    vol = _rafraichir(api_client, jetons["refresh"])  # rejeu de l'ancien jeton

    assert vol.status_code == 401
    assert vol.json()["code"] == "JETON_INVALIDE"
    assert _me(api_client, nouveaux["access"]).status_code == 401
    assert _rafraichir(api_client, nouveaux["refresh"]).status_code == 401
    assert JournalAudit.objects.filter(action="JETON_REUTILISE", auteur=user).exists()


@pytest.mark.parametrize("cle", ["access", "invalide"])
def test_rafraichissement_refuse_un_jeton_non_valide(
    api_client: APIClient, client_connecte: tuple[User, dict[str, str]], cle: str
) -> None:
    _, jetons = client_connecte
    reponse = _rafraichir(api_client, jetons.get(cle, "abc.def.ghi"))
    assert reponse.status_code == 401
    assert reponse.json()["code"] == "JETON_INVALIDE"


def test_session_absolue_de_30_jours(api_client: APIClient) -> None:
    user = ClientFactory()
    ancien = int(time.time()) - int(timedelta(days=30, seconds=1).total_seconds())
    jetons = emettre_jetons(user, mfa=False, auth_time=ancien)
    assert _rafraichir(api_client, jetons["refresh"]).status_code == 401


def test_rafraichissement_refuse_compte_desactive(
    api_client: APIClient, client_connecte: tuple[User, dict[str, str]]
) -> None:
    user, jetons = client_connecte
    User.objects.filter(pk=user.pk).update(is_active=False)
    assert _rafraichir(api_client, jetons["refresh"]).status_code == 401


def test_deconnexion_revoque_immediatement_tous_les_jetons(api_client: APIClient) -> None:
    user = ClientFactory()
    appareil_1 = emettre_jetons(user, mfa=False)
    appareil_2 = emettre_jetons(user, mfa=False)

    reponse = api_client.post(
        "/api/v1/auth/logout/", HTTP_AUTHORIZATION=f"Bearer {appareil_1['access']}"
    )

    assert reponse.status_code == 204
    for jetons in (appareil_1, appareil_2):
        assert _me(api_client, jetons["access"]).status_code == 401
        assert _rafraichir(api_client, jetons["refresh"]).status_code == 401
    assert JournalAudit.objects.filter(action="DECONNEXION", auteur=user).exists()


def test_changement_de_mot_de_passe_revoque_les_jetons(
    api_client: APIClient, client_connecte: tuple[User, dict[str, str]]
) -> None:
    _, jetons = client_connecte
    reponse = api_client.post(
        "/api/v1/me/password/",
        {"mot_de_passe_actuel": MOT_DE_PASSE, "nouveau_mot_de_passe": "Nouveau-Mot-Togo-2027"},
        format="json",
        HTTP_AUTHORIZATION=f"Bearer {jetons['access']}",
    )
    assert reponse.status_code == 204
    assert _me(api_client, jetons["access"]).status_code == 401


def test_desactivation_revoque_les_jetons(
    api_client: APIClient, client_connecte: tuple[User, dict[str, str]]
) -> None:
    user, jetons = client_connecte
    User.objects.filter(pk=user.pk).update(is_active=False)
    assert _me(api_client, jetons["access"]).status_code == 401


def test_revocation_globale(
    api_client: APIClient, client_connecte: tuple[User, dict[str, str]]
) -> None:
    user, jetons = client_connecte
    revoquer_tous_les_jetons(user)
    reponse = _me(api_client, jetons["access"])
    assert reponse.status_code == 401


def test_jeton_staff_sans_second_facteur_refuse(api_client: APIClient) -> None:
    gestionnaire = GestionnaireFactory()
    jetons = emettre_jetons(gestionnaire, mfa=False)
    assert _me(api_client, jetons["access"]).status_code == 401
    assert _me(api_client, emettre_jetons(gestionnaire, mfa=True)["access"]).status_code == 200


def test_en_tete_sans_bearer_refuse(api_client: APIClient) -> None:
    reponse = api_client.get(URL_ME, HTTP_AUTHORIZATION="Basic dXNlcjpwYXNz")
    assert reponse.status_code == 401
