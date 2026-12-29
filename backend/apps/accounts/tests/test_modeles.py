"""Modèles, contraintes en base, validateurs et limitation de débit."""

from __future__ import annotations

from datetime import timedelta
from decimal import Decimal
from typing import Any

import pytest
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.utils import timezone
from rest_framework.test import APIClient
from rest_framework.throttling import SimpleRateThrottle

from apps.accounts import hachage
from apps.accounts.jetons import emettre_jetons
from apps.accounts.models import (
    ClientProfile,
    CodeVerificationEmail,
    JetonUsageUnique,
    ObjetJeton,
    Role,
    StaffProfile,
    User,
)
from apps.accounts.services import utilisateur_systeme
from apps.accounts.tasks import purger_secrets_expires
from apps.accounts.tests.factories import ClientFactory, GestionnaireFactory
from apps.accounts.throttling import AuthParCompteThrottle, AuthParIPThrottle
from apps.accounts.validators import (
    ComplexiteMotDePasseValidator,
    normaliser_identifiant,
    normaliser_telephone,
)

pytestmark = pytest.mark.django_db


# --------------------------------------------------------------------------- validateurs


@pytest.mark.parametrize(
    ("saisie", "attendu"),
    [
        ("90123456", "+22890123456"),
        ("90 12 34 56", "+22890123456"),
        ("+228 90.12.34.56", "+22890123456"),
        ("0022890123456", "+22890123456"),
        ("+33612345678", "+33612345678"),
    ],
)
def test_normalisation_du_telephone(saisie: str, attendu: str) -> None:
    assert normaliser_telephone(saisie) == attendu


@pytest.mark.parametrize("saisie", ["123", "abcdefgh", "+0123456789", "9012345"])
def test_telephone_invalide(saisie: str) -> None:
    with pytest.raises(ValidationError):
        normaliser_telephone(saisie)


def test_normalisation_de_l_identifiant() -> None:
    assert normaliser_identifiant(" Kofi@Exemple.TG ") == ("email", "kofi@exemple.tg")
    assert normaliser_identifiant("90123456") == ("telephone", "+22890123456")
    assert normaliser_identifiant("n'importe quoi") is None


@pytest.mark.parametrize(
    ("mot_de_passe", "valide"),
    [
        ("abcdefghijkl", False),
        ("abcdefgh1234", False),
        ("Abcdefgh1234", True),
        ("abcdefgh-1234", True),
        ("une phrase de passe longue", True),
    ],
)
def test_complexite_du_mot_de_passe(mot_de_passe: str, valide: bool) -> None:
    validateur = ComplexiteMotDePasseValidator()
    if valide:
        validateur.validate(mot_de_passe)
    else:
        with pytest.raises(ValidationError):
            validateur.validate(mot_de_passe)
    assert "3 types" in validateur.get_help_text()


def test_codes_et_jetons_generes() -> None:
    assert len(hachage.code_numerique()) == 6
    code = hachage.code_secours()
    assert len(code) == 9
    assert code[4] == "-"
    assert hachage.normaliser_code_secours(code.lower()) == code.replace("-", "")
    assert len(hachage.jeton_lien()) >= 43
    assert hachage.correspond("123456", hachage.empreinte("123456"))
    assert not hachage.correspond("123457", hachage.empreinte("123456"))


# --------------------------------------------------------------------------- modèles


def test_email_toujours_en_minuscules_en_base() -> None:
    with pytest.raises(IntegrityError), transaction.atomic():
        User.objects.bulk_create([User(email="Majuscule@Exemple.tg", prenom="A", nom="B")])


def test_telephone_au_format_e164_en_base() -> None:
    with pytest.raises(IntegrityError), transaction.atomic():
        User.objects.filter(pk=ClientFactory().pk).update(telephone="90123456")


def test_coordonnees_bornees_en_base() -> None:
    client = ClientFactory()
    with pytest.raises(IntegrityError), transaction.atomic():
        ClientProfile.objects.filter(user=client).update(latitude=Decimal("91"))


def test_creation_utilisateur_normalise_l_email() -> None:
    user = User.objects.create_user("  Kofi@Exemple.TG", "Mot-De-Passe-2026", prenom="K", nom="A")
    assert user.email == "kofi@exemple.tg"
    assert user.role == Role.CLIENT
    with pytest.raises(ValueError, match="obligatoire"):
        User.objects.create_user("", None)


def test_createsuperuser_cree_un_admin_avec_profil_staff() -> None:
    admin = User.objects.create_superuser(
        "chef@exemple.tg", "Mot-De-Passe-2026", prenom="C", nom="D"
    )
    assert admin.role == Role.ADMIN
    assert admin.email_verifie is True
    assert admin.is_staff
    assert admin.is_superuser
    assert admin.has_perm("accounts.view_user")
    assert admin.has_module_perms("accounts")
    assert admin.has_perms(["accounts.view_user"])
    assert StaffProfile.objects.get(user=admin).role == Role.ADMIN


def test_seul_l_admin_accede_a_l_admin_django() -> None:
    gestionnaire = GestionnaireFactory()
    assert gestionnaire.est_staff is True
    assert gestionnaire.is_staff is False
    assert gestionnaire.has_perm("accounts.view_user") is False


def test_utilisateur_systeme_recree_si_absent() -> None:
    systeme = utilisateur_systeme()
    assert (systeme.role, systeme.is_active, systeme.has_usable_password()) == (
        Role.SYSTEME,
        False,
        False,
    )
    assert utilisateur_systeme().pk == systeme.pk


def test_representations_textuelles() -> None:
    client = ClientFactory(prenom="Ama", nom="Mensah")
    assert str(client) == "Ama Mensah"
    assert client.get_full_name() == "Ama Mensah"
    assert client.get_short_name() == "Ama"
    assert str(client.profil_client).startswith("Client")
    assert str(GestionnaireFactory().profil_staff).startswith("Staff")


# --------------------------------------------------------------------------- limitation de débit


@pytest.fixture
def debits_reduits(monkeypatch: pytest.MonkeyPatch) -> None:
    taux = {**SimpleRateThrottle.THROTTLE_RATES, "auth": "3/min", "auth_compte": "2/min"}
    monkeypatch.setattr(AuthParIPThrottle, "THROTTLE_RATES", taux)
    monkeypatch.setattr(AuthParCompteThrottle, "THROTTLE_RATES", taux)


def _connexion(api_client: APIClient, identifiant: str, ip: str) -> Any:
    return api_client.post(
        "/api/v1/auth/login/",
        {"identifiant": identifiant, "mot_de_passe": "x"},
        format="json",
        REMOTE_ADDR=ip,
    )


@pytest.mark.usefixtures("debits_reduits")
def test_limitation_par_ip(api_client: APIClient) -> None:
    for i in range(3):
        assert _connexion(api_client, f"compte{i}@exemple.tg", "10.0.0.1").status_code == 401
    reponse = _connexion(api_client, "compte9@exemple.tg", "10.0.0.1")
    assert reponse.status_code == 429
    assert reponse.json()["code"] == "TROP_DE_REQUETES"
    assert "Retry-After" in reponse.headers


@pytest.mark.usefixtures("debits_reduits")
def test_limitation_par_compte_quelle_que_soit_l_ip(api_client: APIClient) -> None:
    assert _connexion(api_client, "cible@exemple.tg", "10.0.0.1").status_code == 401
    assert _connexion(api_client, "CIBLE@exemple.tg", "10.0.0.2").status_code == 401
    assert _connexion(api_client, "cible@exemple.tg", "10.0.0.3").status_code == 429


# --------------------------------------------------------------------------- purge


def test_purge_des_secrets_expires() -> None:
    user = ClientFactory()
    passe = timezone.now() - timedelta(days=2)
    futur = timezone.now() + timedelta(minutes=5)
    CodeVerificationEmail.objects.create(user=user, code_hash="a", expire_le=passe)
    CodeVerificationEmail.objects.create(user=user, code_hash="b", expire_le=futur)
    JetonUsageUnique.objects.create(
        user=user, objet=ObjetJeton.REINITIALISATION, jeton_hash="x", expire_le=passe
    )
    emettre_jetons(user, mfa=False)

    bilan = purger_secrets_expires.delay().get()

    assert bilan == {"codes": 1, "liens": 1, "jwt": 0}
    assert CodeVerificationEmail.objects.filter(user=user).count() == 1
