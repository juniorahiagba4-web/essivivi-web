"""Gestion des comptes par l'administrateur (users/)."""

from __future__ import annotations

import re
from datetime import timedelta
from typing import Any

import pytest
from django.core import mail
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts.jetons import emettre_jetons
from apps.accounts.models import LivreurProfile, Role, StaffProfile, User
from apps.accounts.services import OperationInterdite, _proteger_dernier_admin
from apps.accounts.tests.factories import (
    AdminFactory,
    ClientFactory,
    GestionnaireFactory,
    LivreurFactory,
    activer_totp,
)
from apps.audit.models import JournalAudit

pytestmark = pytest.mark.django_db

URL = "/api/v1/users/"


@pytest.fixture
def admin() -> User:
    return AdminFactory()


@pytest.fixture
def api(admin: User, client_de: Any) -> APIClient:
    client: APIClient = client_de(admin)
    return client


def test_liste_des_comptes_sans_le_compte_systeme(api: APIClient) -> None:
    ClientFactory(nom="Agbeko")
    LivreurFactory()
    reponse = api.get(URL)

    assert reponse.status_code == 200
    roles = {u["role"] for u in reponse.json()["results"]}
    assert Role.SYSTEME not in roles
    assert reponse.json()["count"] == 3  # admin + client + livreur


def test_liste_filtree_par_role_et_recherche(api: APIClient) -> None:
    ClientFactory(nom="Agbeko")
    ClientFactory(nom="Dossou")
    LivreurFactory(nom="Agbeko")
    corps = api.get(URL, {"role": "CLIENT", "recherche": "agbe"}).json()
    assert [u["nom"] for u in corps["results"]] == ["Agbeko"]


def test_creation_d_un_livreur_envoie_un_lien_d_activation(
    api: APIClient, admin: User, django_capture_on_commit_callbacks: Any
) -> None:
    with django_capture_on_commit_callbacks(execute=True):
        reponse = api.post(
            URL,
            {
                "email": "Komla@Exemple.tg",
                "prenom": "Komla",
                "nom": "Ayivi",
                "role": "LIVREUR",
                "matricule": "LIV-0100",
                "telephone": "92 00 00 00",
            },
            format="json",
        )

    assert reponse.status_code == 201
    corps = reponse.json()
    assert (corps["email"], corps["role"], corps["active"], corps["matricule"]) == (
        "komla@exemple.tg",
        "LIVREUR",
        False,
        "LIV-0100",
    )
    livreur = User.objects.get(pk=corps["id"])
    assert livreur.has_usable_password() is False
    assert LivreurProfile.objects.get(user=livreur).statut == "HORS_SERVICE"
    assert JournalAudit.objects.get(action="COMPTE_CREE").auteur == admin
    lien = re.search(r"activer-compte#jeton=([\w-]+)", str(mail.outbox[-1].body))
    assert lien

    activation = APIClient().post(
        "/api/v1/auth/activate/",
        {"jeton": lien.group(1), "mot_de_passe": "Moto-Lome-Express-26"},
        format="json",
    )
    assert activation.status_code == 200
    livreur.refresh_from_db()
    assert livreur.check_password("Moto-Lome-Express-26")
    assert livreur.email_verifie is True
    assert JournalAudit.objects.filter(action="COMPTE_ACTIVE", auteur=livreur).exists()


def test_creation_d_un_gestionnaire(api: APIClient) -> None:
    reponse = api.post(
        URL,
        {"email": "g@exemple.tg", "prenom": "G", "nom": "H", "role": "GESTIONNAIRE"},
        format="json",
    )
    assert reponse.status_code == 201
    assert StaffProfile.objects.filter(user_id=reponse.json()["id"]).exists()


@pytest.mark.parametrize(
    ("donnees", "champ"),
    [
        ({"role": "CLIENT"}, "role"),
        ({"role": "SYSTEME"}, "role"),
        ({"role": "LIVREUR"}, "matricule"),
        ({"email": "existant@exemple.tg"}, "email"),
        ({"role": "LIVREUR", "matricule": "LIV-0001"}, "matricule"),
        ({"telephone": "+22890000001"}, "telephone"),
    ],
)
def test_creation_refusee(api: APIClient, donnees: dict[str, str], champ: str) -> None:
    LivreurFactory(
        email="existant@exemple.tg", profil__matricule="LIV-0001", telephone="+22890000001"
    )
    reponse = api.post(
        URL,
        {
            "email": "nouveau@exemple.tg",
            "prenom": "N",
            "nom": "O",
            "role": "GESTIONNAIRE",
            **donnees,
        },
        format="json",
    )
    assert reponse.status_code == 400
    assert champ in {e["champ"] for e in reponse.json()["errors"]}


def test_modification_d_un_compte(api: APIClient) -> None:
    cible = LivreurFactory()
    reponse = api.patch(f"{URL}{cible.pk}/", {"nom": "Nouveau", "role": "ADMIN"}, format="json")
    assert reponse.status_code == 200
    cible.refresh_from_db()
    assert (cible.nom, cible.role) == ("Nouveau", Role.LIVREUR)


def test_changement_de_role_revoque_les_jetons(api: APIClient, client_de: Any) -> None:
    cible = GestionnaireFactory()
    jetons = emettre_jetons(cible, mfa=True)

    reponse = api.post(f"{URL}{cible.pk}/role/", {"role": "ADMIN"}, format="json")

    assert reponse.status_code == 200
    assert reponse.json()["role"] == "ADMIN"
    assert JournalAudit.objects.get(action="ROLE_CHANGE").details == {
        "ancien": "GESTIONNAIRE",
        "nouveau": "ADMIN",
    }
    assert (
        APIClient().get("/api/v1/me/", HTTP_AUTHORIZATION=f"Bearer {jetons['access']}").status_code
        == 401
    )


@pytest.mark.parametrize("fabrique", [ClientFactory, LivreurFactory])
def test_changement_de_role_limite_au_staff(api: APIClient, fabrique: Any) -> None:
    reponse = api.post(f"{URL}{fabrique().pk}/role/", {"role": "ADMIN"}, format="json")
    assert reponse.status_code == 409
    assert reponse.json()["code"] == "OPERATION_INTERDITE"


def test_changement_de_role_meme_role_sans_effet(api: APIClient) -> None:
    cible = GestionnaireFactory()
    assert (
        api.post(f"{URL}{cible.pk}/role/", {"role": "GESTIONNAIRE"}, format="json").status_code
        == 200
    )
    assert not JournalAudit.objects.filter(action="ROLE_CHANGE").exists()


@pytest.mark.parametrize("action", ["role", "deactivate", "reset-2fa"])
def test_actions_interdites_sur_son_propre_compte(api: APIClient, admin: User, action: str) -> None:
    reponse = api.post(f"{URL}{admin.pk}/{action}/", {"role": "GESTIONNAIRE"}, format="json")
    assert reponse.status_code == 409


def test_le_dernier_administrateur_actif_est_protege(admin: User, client_de: Any) -> None:
    autre = AdminFactory()
    api_autre = client_de(autre)
    # Deux admins : l'un peut rétrograder l'autre.
    assert (
        api_autre.post(
            f"{URL}{admin.pk}/role/", {"role": "GESTIONNAIRE"}, format="json"
        ).status_code
        == 200
    )
    # `autre` est désormais le seul admin : aucun chemin ne doit le retirer.
    with pytest.raises(OperationInterdite, match="au moins un administrateur"):
        _proteger_dernier_admin(autre)


def test_desactivation_et_reactivation(api: APIClient) -> None:
    cible = ClientFactory()
    jetons = emettre_jetons(cible, mfa=False)

    reponse = api.post(f"{URL}{cible.pk}/deactivate/")
    assert reponse.status_code == 200
    assert reponse.json()["is_active"] is False
    assert (
        APIClient().get("/api/v1/me/", HTTP_AUTHORIZATION=f"Bearer {jetons['access']}").status_code
        == 401
    )

    assert api.post(f"{URL}{cible.pk}/reactivate/").json()["is_active"] is True
    actions = set(JournalAudit.objects.values_list("action", flat=True))
    assert {"COMPTE_DESACTIVE", "COMPTE_REACTIVE"} <= actions


def test_deverrouillage(api: APIClient) -> None:
    cible = ClientFactory(
        echecs_connexion=6, verrouille_jusqua=timezone.now() + timedelta(minutes=5)
    )
    assert api.get(f"{URL}{cible.pk}/").json()["verrouille"] is True
    reponse = api.post(f"{URL}{cible.pk}/unlock/")
    assert reponse.status_code == 200
    assert reponse.json()["verrouille"] is False


def test_reinitialisation_de_la_2fa(api: APIClient) -> None:
    cible = GestionnaireFactory()
    activer_totp(cible)
    reponse = api.post(f"{URL}{cible.pk}/reset-2fa/")
    assert reponse.status_code == 200
    assert reponse.json()["deux_facteurs_actif"] is False
    assert JournalAudit.objects.filter(action="DEUX_FACTEURS_REINITIALISE").exists()


def test_renvoi_du_lien_d_activation(
    api: APIClient, django_capture_on_commit_callbacks: Any
) -> None:
    cible = User.objects.create_user(
        "attente@exemple.tg", None, prenom="A", nom="B", role=Role.LIVREUR
    )
    with django_capture_on_commit_callbacks(execute=True):
        assert api.post(f"{URL}{cible.pk}/resend-activation/").status_code == 202
    assert "activer-compte#jeton=" in mail.outbox[-1].body
    # Compte déjà activé : refus.
    assert api.post(f"{URL}{ClientFactory().pk}/resend-activation/").status_code == 409


def test_compte_systeme_introuvable_par_l_api(api: APIClient) -> None:
    systeme = User.objects.get(role=Role.SYSTEME)
    assert api.get(f"{URL}{systeme.pk}/").status_code == 404
    assert api.post(f"{URL}{systeme.pk}/reactivate/").status_code == 404
