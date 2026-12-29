"""Réinitialisation (jeton 30 min, usage unique), activation de compte, changement."""

from __future__ import annotations

import re
from datetime import timedelta
from typing import Any

import pytest
from django.core import mail
from django.core.cache import cache
from django.utils import timezone
from freezegun import freeze_time
from rest_framework.test import APIClient

from apps.accounts.jetons import emettre_jetons
from apps.accounts.models import JetonUsageUnique, User
from apps.accounts.tests.factories import MOT_DE_PASSE, ClientFactory
from apps.audit.models import JournalAudit

pytestmark = pytest.mark.django_db

URL_DEMANDE = "/api/v1/auth/password/reset/"
URL_CONFIRMER = "/api/v1/auth/password/reset/confirm/"
URL_ACTIVER = "/api/v1/auth/activate/"
NOUVEAU = "Nouveau-Mot-Togo-2027"


def _jeton_dans(corps: object) -> str:
    trouve = re.search(r"#jeton=([\w-]+)", str(corps))
    assert trouve, corps
    return trouve.group(1)


def _demander(api_client: APIClient, capture: Any, email: str) -> Any:
    with capture(execute=True):
        return api_client.post(URL_DEMANDE, {"email": email}, format="json")


@pytest.fixture
def demande(api_client: APIClient, django_capture_on_commit_callbacks: Any) -> tuple[User, str]:
    user = ClientFactory(email="afi@exemple.tg")
    reponse = _demander(api_client, django_capture_on_commit_callbacks, "AFI@exemple.tg")
    assert reponse.status_code == 202
    return user, _jeton_dans(mail.outbox[-1].body)


def test_demande_envoie_un_lien_avec_jeton_dans_le_fragment(demande: tuple[User, str]) -> None:
    user, jeton = demande
    assert "https://front.test/reinitialiser-mot-de-passe#jeton=" in mail.outbox[-1].body
    stocke = JetonUsageUnique.objects.get(user=user)
    assert stocke.jeton_hash != jeton  # stocké haché
    assert stocke.expire_le - stocke.cree_le == timedelta(minutes=30)
    assert JournalAudit.objects.filter(action="MDP_REINITIALISATION_DEMANDEE", auteur=user).exists()


def test_demande_pour_adresse_inconnue_meme_reponse(
    api_client: APIClient, django_capture_on_commit_callbacks: Any
) -> None:
    ClientFactory(email="afi@exemple.tg")
    connue = _demander(api_client, django_capture_on_commit_callbacks, "afi@exemple.tg")
    inconnue = _demander(api_client, django_capture_on_commit_callbacks, "personne@exemple.tg")

    assert connue.status_code == inconnue.status_code == 202
    assert connue.json() == inconnue.json()
    assert len(mail.outbox) == 1


def test_reinitialisation_avec_jeton_valide(
    api_client: APIClient, demande: tuple[User, str], django_capture_on_commit_callbacks: Any
) -> None:
    user, jeton = demande
    User.objects.filter(pk=user.pk).update(
        echecs_connexion=7, verrouille_jusqua=timezone.now() + timedelta(hours=1)
    )
    anciens = emettre_jetons(user, mfa=False)

    with django_capture_on_commit_callbacks(execute=True):
        reponse = api_client.post(
            URL_CONFIRMER, {"jeton": jeton, "mot_de_passe": NOUVEAU}, format="json"
        )

    assert reponse.status_code == 200
    user.refresh_from_db()
    assert user.check_password(NOUVEAU)
    assert (user.echecs_connexion, user.verrouille_jusqua) == (0, None)
    assert (
        api_client.get("/api/v1/me/", HTTP_AUTHORIZATION=f"Bearer {anciens['access']}").status_code
        == 401
    )
    assert "être modifié" in mail.outbox[-1].body
    assert JournalAudit.objects.filter(action="MDP_REINITIALISE", auteur=user).exists()
    # Usage unique.
    rejeu = api_client.post(
        URL_CONFIRMER, {"jeton": jeton, "mot_de_passe": "Encore-Autre-2028!"}, format="json"
    )
    assert rejeu.status_code == 400
    assert rejeu.json()["code"] == "JETON_INVALIDE"


def test_jeton_expire_apres_30_minutes(api_client: APIClient, demande: tuple[User, str]) -> None:
    _, jeton = demande
    with freeze_time(timezone.now() + timedelta(minutes=30, seconds=1)):
        reponse = api_client.post(
            URL_CONFIRMER, {"jeton": jeton, "mot_de_passe": NOUVEAU}, format="json"
        )
    assert reponse.status_code == 400


def test_nouvelle_demande_invalide_l_ancien_jeton(
    api_client: APIClient, demande: tuple[User, str], django_capture_on_commit_callbacks: Any
) -> None:
    _, ancien = demande
    cache.clear()
    _demander(api_client, django_capture_on_commit_callbacks, "afi@exemple.tg")
    nouveau = _jeton_dans(mail.outbox[-1].body)

    assert (
        api_client.post(
            URL_CONFIRMER, {"jeton": ancien, "mot_de_passe": NOUVEAU}, format="json"
        ).status_code
        == 400
    )
    assert (
        api_client.post(
            URL_CONFIRMER, {"jeton": nouveau, "mot_de_passe": NOUVEAU}, format="json"
        ).status_code
        == 200
    )


def test_mot_de_passe_faible_ne_consomme_pas_le_jeton(
    api_client: APIClient, demande: tuple[User, str]
) -> None:
    _, jeton = demande
    faible = api_client.post(
        URL_CONFIRMER, {"jeton": jeton, "mot_de_passe": "afi@exemple"}, format="json"
    )
    assert faible.status_code == 400
    assert faible.json()["errors"][0]["champ"] == "mot_de_passe"
    assert (
        api_client.post(
            URL_CONFIRMER, {"jeton": jeton, "mot_de_passe": NOUVEAU}, format="json"
        ).status_code
        == 200
    )


def test_jeton_de_reinitialisation_refuse_pour_l_activation(
    api_client: APIClient, demande: tuple[User, str]
) -> None:
    _, jeton = demande
    assert (
        api_client.post(
            URL_ACTIVER, {"jeton": jeton, "mot_de_passe": NOUVEAU}, format="json"
        ).status_code
        == 400
    )


def test_demande_limitee_a_un_envoi_par_minute(
    api_client: APIClient, demande: tuple[User, str], django_capture_on_commit_callbacks: Any
) -> None:
    envoyes = len(mail.outbox)
    _demander(api_client, django_capture_on_commit_callbacks, "afi@exemple.tg")
    assert len(mail.outbox) == envoyes


# --------------------------------------------------------------------------- changement


def test_changement_refuse_si_mot_de_passe_actuel_faux(client_de: Any) -> None:
    user = ClientFactory()
    reponse = client_de(user).post(
        "/api/v1/me/password/",
        {"mot_de_passe_actuel": "Pas-Le-Bon-2026!", "nouveau_mot_de_passe": NOUVEAU},
        format="json",
    )
    assert reponse.status_code == 400
    assert reponse.json()["errors"][0]["champ"] == "mot_de_passe_actuel"
    user.refresh_from_db()
    assert user.check_password(MOT_DE_PASSE)


def test_changement_valide_le_nouveau_mot_de_passe(client_de: Any) -> None:
    user = ClientFactory()
    reponse = client_de(user).post(
        "/api/v1/me/password/",
        {"mot_de_passe_actuel": MOT_DE_PASSE, "nouveau_mot_de_passe": "simple"},
        format="json",
    )
    assert reponse.status_code == 400
    assert reponse.json()["errors"][0]["champ"] == "nouveau_mot_de_passe"


def test_changement_journalise_et_notifie(
    client_de: Any, django_capture_on_commit_callbacks: Any
) -> None:
    user = ClientFactory()
    with django_capture_on_commit_callbacks(execute=True):
        reponse = client_de(user).post(
            "/api/v1/me/password/",
            {"mot_de_passe_actuel": MOT_DE_PASSE, "nouveau_mot_de_passe": NOUVEAU},
            format="json",
        )
    assert reponse.status_code == 204
    assert JournalAudit.objects.filter(action="MDP_CHANGE", auteur=user).exists()
    assert mail.outbox[-1].to == [user.email]
