"""Inscription client et vérification de l'adresse e-mail."""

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

from apps.accounts.models import ClientProfile, CodeVerificationEmail, Role, User
from apps.accounts.tests.factories import MOT_DE_PASSE, ClientFactory
from apps.audit.models import JournalAudit

pytestmark = pytest.mark.django_db

URL_INSCRIPTION = "/api/v1/auth/register/"
URL_VERIFIER = "/api/v1/auth/email/verify/"
URL_RENVOI = "/api/v1/auth/email/resend/"


def _donnees(**surcharges: Any) -> dict[str, Any]:
    return {
        "email": "Ama.Mensah@Exemple.tg",
        "mot_de_passe": MOT_DE_PASSE,
        "prenom": "Ama",
        "nom": "Mensah",
        "telephone": "90 12 34 56",
        "type_client": "BAR",
        "adresse_defaut": "Bè, rue 12",
        "latitude": "6.137800",
        "longitude": "1.212300",
        **surcharges,
    }


def _code_dans(corps: object) -> str:
    trouve = re.search(r"\b(\d{6})\b", str(corps))
    assert trouve, corps
    return trouve.group(1)


def _inscrire(api_client: APIClient, capture: Any, **surcharges: Any) -> Any:
    with capture(execute=True):
        return api_client.post(URL_INSCRIPTION, _donnees(**surcharges), format="json")


def test_inscription_cree_un_client_non_verifie_et_envoie_un_code(
    api_client: APIClient, django_capture_on_commit_callbacks: Any
) -> None:
    reponse = _inscrire(api_client, django_capture_on_commit_callbacks)

    assert reponse.status_code == 202
    user = User.objects.get(email="ama.mensah@exemple.tg")
    assert user.role == Role.CLIENT
    assert user.email_verifie is False
    assert user.telephone == "+22890123456"
    assert user.check_password(MOT_DE_PASSE)
    profil = ClientProfile.objects.get(user=user)
    assert profil.type_client == "BAR"
    assert profil.prepaiement_exige is False
    assert len(mail.outbox) == 1
    code = _code_dans(mail.outbox[0].body)
    assert CodeVerificationEmail.objects.get(user=user).code_hash != code  # stocké haché
    assert JournalAudit.objects.filter(action="INSCRIPTION", entite_id=str(user.pk)).exists()


def test_inscription_ignore_les_champs_sensibles_envoyes(
    api_client: APIClient, django_capture_on_commit_callbacks: Any
) -> None:
    """Assignation de masse : rôle, vérification et prépaiement ne viennent jamais du client."""
    _inscrire(
        api_client,
        django_capture_on_commit_callbacks,
        role="ADMIN",
        email_verifie=True,
        prepaiement_exige=True,
        is_active=False,
    )
    user = User.objects.get(email="ama.mensah@exemple.tg")
    assert (user.role, user.email_verifie, user.is_active) == (Role.CLIENT, False, True)
    assert user.profil_client.prepaiement_exige is False


def test_inscription_adresse_existante_meme_reponse_sans_creation(
    api_client: APIClient, django_capture_on_commit_callbacks: Any
) -> None:
    existant = ClientFactory(email="ama.mensah@exemple.tg")
    reference = _inscrire(
        api_client, django_capture_on_commit_callbacks, email="nouveau@exemple.tg"
    )
    mail.outbox.clear()

    reponse = _inscrire(api_client, django_capture_on_commit_callbacks, telephone="")

    assert reponse.status_code == reference.status_code == 202
    assert reponse.json() == reference.json()
    assert User.objects.filter(email="ama.mensah@exemple.tg").count() == 1
    existant.refresh_from_db()
    assert existant.check_password(MOT_DE_PASSE)  # mot de passe inchangé
    assert len(mail.outbox) == 1
    assert "déjà un compte" in mail.outbox[0].body


def test_inscription_compte_non_verifie_existant_renvoie_un_code(
    api_client: APIClient, django_capture_on_commit_callbacks: Any
) -> None:
    _inscrire(api_client, django_capture_on_commit_callbacks)
    cache.clear()  # délai anti-bombardement écoulé
    mail.outbox.clear()

    _inscrire(api_client, django_capture_on_commit_callbacks)

    assert len(mail.outbox) == 1
    assert _code_dans(mail.outbox[0].body)


def test_inscription_telephone_deja_utilise(
    api_client: APIClient, django_capture_on_commit_callbacks: Any
) -> None:
    ClientFactory(telephone="+22890123456")
    reponse = _inscrire(api_client, django_capture_on_commit_callbacks)

    assert reponse.status_code == 202
    assert not User.objects.filter(email="ama.mensah@exemple.tg").exists()
    assert "numéro de téléphone" in mail.outbox[0].body


@pytest.mark.parametrize(
    "mot_de_passe",
    [
        "Court-1!",  # trop court
        "password1234",  # trop commun
        "123456789012345",  # uniquement des chiffres
        "abcdefghijkl",  # une seule famille de caractères
        "ama.mensah@exemple",  # trop proche de l'e-mail
    ],
)
def test_inscription_refuse_les_mots_de_passe_faibles(
    api_client: APIClient, mot_de_passe: str
) -> None:
    reponse = api_client.post(URL_INSCRIPTION, _donnees(mot_de_passe=mot_de_passe), format="json")

    assert reponse.status_code == 400
    assert reponse.json()["code"] == "VALIDATION"
    assert {e["champ"] for e in reponse.json()["errors"]} == {"mot_de_passe"}
    assert not User.objects.filter(role=Role.CLIENT).exists()


def test_phrase_de_passe_longue_acceptee_sans_complexite(
    api_client: APIClient, django_capture_on_commit_callbacks: Any
) -> None:
    reponse = _inscrire(
        api_client,
        django_capture_on_commit_callbacks,
        mot_de_passe="le fleuve mono coule vers la mer",
    )
    assert reponse.status_code == 202


@pytest.mark.parametrize(
    ("champ", "valeur"),
    [("telephone", "12"), ("latitude", "95"), ("longitude", "-181"), ("email", "pas-un-email")],
)
def test_inscription_valide_les_formats(api_client: APIClient, champ: str, valeur: str) -> None:
    reponse = api_client.post(URL_INSCRIPTION, _donnees(**{champ: valeur}), format="json")
    assert reponse.status_code == 400
    assert reponse.json()["errors"][0]["champ"] == champ


# --------------------------------------------------------------------------- vérification


@pytest.fixture
def inscrit(api_client: APIClient, django_capture_on_commit_callbacks: Any) -> tuple[User, str]:
    _inscrire(api_client, django_capture_on_commit_callbacks)
    user = User.objects.get(email="ama.mensah@exemple.tg")
    return user, _code_dans(mail.outbox[-1].body)


def test_verification_email_avec_le_bon_code(
    api_client: APIClient, inscrit: tuple[User, str]
) -> None:
    user, code = inscrit
    reponse = api_client.post(
        URL_VERIFIER, {"email": "AMA.mensah@exemple.tg", "code": code}, format="json"
    )

    assert reponse.status_code == 200
    user.refresh_from_db()
    assert user.email_verifie is True
    assert JournalAudit.objects.filter(action="EMAIL_VERIFIE").exists()
    # Usage unique.
    assert (
        api_client.post(
            URL_VERIFIER, {"email": user.email, "code": code}, format="json"
        ).status_code
        == 400
    )


def test_verification_email_5_essais_maximum(
    api_client: APIClient, inscrit: tuple[User, str]
) -> None:
    user, code = inscrit
    faux = "000000" if code != "000000" else "111111"
    for _ in range(5):
        reponse = api_client.post(URL_VERIFIER, {"email": user.email, "code": faux}, format="json")
        assert reponse.status_code == 400
        assert reponse.json()["code"] == "CODE_INVALIDE"

    reponse = api_client.post(URL_VERIFIER, {"email": user.email, "code": code}, format="json")

    assert reponse.status_code == 400
    user.refresh_from_db()
    assert user.email_verifie is False


def test_verification_email_code_expire_apres_10_minutes(
    api_client: APIClient, inscrit: tuple[User, str]
) -> None:
    user, code = inscrit
    with freeze_time(timezone.now() + timedelta(minutes=10, seconds=1)):
        reponse = api_client.post(URL_VERIFIER, {"email": user.email, "code": code}, format="json")
    assert reponse.status_code == 400


def test_verification_email_inconnu_meme_erreur(
    api_client: APIClient, inscrit: tuple[User, str]
) -> None:
    _, code = inscrit
    inconnu = api_client.post(
        URL_VERIFIER, {"email": "inconnu@exemple.tg", "code": code}, format="json"
    )
    faux = api_client.post(
        URL_VERIFIER,
        {"email": "ama.mensah@exemple.tg", "code": "999999" if code != "999999" else "888888"},
        format="json",
    )
    assert inconnu.status_code == faux.status_code == 400
    assert inconnu.json()["detail"] == faux.json()["detail"]


def test_renvoi_du_code_invalide_le_precedent(
    api_client: APIClient, inscrit: tuple[User, str], django_capture_on_commit_callbacks: Any
) -> None:
    user, ancien = inscrit
    cache.clear()
    with django_capture_on_commit_callbacks(execute=True):
        reponse = api_client.post(URL_RENVOI, {"email": user.email}, format="json")
    assert reponse.status_code == 202
    nouveau = _code_dans(mail.outbox[-1].body)

    if ancien != nouveau:
        assert (
            api_client.post(
                URL_VERIFIER, {"email": user.email, "code": ancien}, format="json"
            ).status_code
            == 400
        )
    assert (
        api_client.post(
            URL_VERIFIER, {"email": user.email, "code": nouveau}, format="json"
        ).status_code
        == 200
    )


def test_renvoi_limite_a_un_envoi_par_minute(
    api_client: APIClient, inscrit: tuple[User, str], django_capture_on_commit_callbacks: Any
) -> None:
    user, _ = inscrit
    envoyes = len(mail.outbox)
    with django_capture_on_commit_callbacks(execute=True):
        for _ in range(3):
            api_client.post(URL_RENVOI, {"email": user.email}, format="json")
    assert len(mail.outbox) == envoyes


def test_renvoi_adresse_inconnue_meme_reponse(api_client: APIClient) -> None:
    reponse = api_client.post(URL_RENVOI, {"email": "inconnu@exemple.tg"}, format="json")
    assert reponse.status_code == 202
    assert len(mail.outbox) == 0
