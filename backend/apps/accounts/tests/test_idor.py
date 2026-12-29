"""Autorisation : rôles, anti-IDOR, admin Django et documentation protégés par la 2FA."""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any

import pytest
from django.conf import settings
from django.contrib.sessions.middleware import SessionMiddleware
from django.test import RequestFactory
from rest_framework.test import APIClient

from apps.accounts.admin_site import SiteAdminEssivivi
from apps.accounts.permissions import EstAdmin, EstClient, EstGestionnaire, EstLivreur
from apps.accounts.tests.factories import (
    AdminFactory,
    ClientFactory,
    GestionnaireFactory,
    LivreurFactory,
)

pytestmark = pytest.mark.django_db

FABRIQUES_NON_ADMIN = [ClientFactory, LivreurFactory, GestionnaireFactory]


def _routes_admin(cible_id: str) -> list[tuple[str, str]]:
    return [
        ("get", "/api/v1/users/"),
        ("post", "/api/v1/users/"),
        ("get", f"/api/v1/users/{cible_id}/"),
        ("patch", f"/api/v1/users/{cible_id}/"),
        ("post", f"/api/v1/users/{cible_id}/role/"),
        ("post", f"/api/v1/users/{cible_id}/deactivate/"),
        ("post", f"/api/v1/users/{cible_id}/reactivate/"),
        ("post", f"/api/v1/users/{cible_id}/unlock/"),
        ("post", f"/api/v1/users/{cible_id}/reset-2fa/"),
        ("post", f"/api/v1/users/{cible_id}/resend-activation/"),
        ("get", "/api/v1/audit/"),
    ]


@pytest.mark.parametrize("fabrique", FABRIQUES_NON_ADMIN)
def test_routes_admin_refusees_aux_autres_roles(client_de: Any, fabrique: Any) -> None:
    acteur = fabrique()
    cible = ClientFactory()
    api = client_de(acteur)
    for methode, url in _routes_admin(str(cible.pk)):
        reponse = getattr(api, methode)(url, {}, format="json")
        assert reponse.status_code == 403, (methode, url)
        assert reponse.json()["code"] == "ACCES_REFUSE"


def test_routes_admin_refusees_aux_anonymes(api_client: APIClient) -> None:
    cible = ClientFactory()
    for methode, url in _routes_admin(str(cible.pk)):
        assert getattr(api_client, methode)(url, {}, format="json").status_code == 401, (
            methode,
            url,
        )


def test_un_client_ne_lit_que_son_propre_profil(client_de: Any) -> None:
    """/me/ ne prend aucun identifiant : impossible de viser le compte d'un autre."""
    victime = ClientFactory(prenom="Victime")
    attaquant = ClientFactory(prenom="Attaquant")
    corps = client_de(attaquant).get("/api/v1/me/", {"id": str(victime.pk)}).json()
    assert corps["id"] == str(attaquant.pk)
    assert client_de(attaquant).get(f"/api/v1/users/{victime.pk}/").status_code == 403


def test_matrice_des_permissions_par_role() -> None:
    roles = {
        "CLIENT": ClientFactory(),
        "LIVREUR": LivreurFactory(),
        "GESTIONNAIRE": GestionnaireFactory(),
        "ADMIN": AdminFactory(),
    }
    attendu = {
        EstClient: {"CLIENT"},
        EstLivreur: {"LIVREUR"},
        EstGestionnaire: {"GESTIONNAIRE", "ADMIN"},
        EstAdmin: {"ADMIN"},
    }
    for permission, autorises in attendu.items():
        for role, user in roles.items():
            requete: Any = SimpleNamespace(user=user)
            autorise = permission().has_permission(requete, None)
            assert autorise is (role in autorises), (permission, role)
        anonyme: Any = SimpleNamespace(user=None)
        assert permission().has_permission(anonyme, None) is False


# --------------------------------------------------------------------------- admin Django et docs


def _requete(user: Any, verifie: bool) -> Any:
    requete = RequestFactory().get("/")
    SessionMiddleware(lambda r: None).process_request(requete)  # type: ignore[arg-type]
    user.is_verified = lambda: verifie
    requete.user = user
    return requete


@pytest.mark.parametrize(
    ("fabrique", "verifie", "autorise"),
    [
        (AdminFactory, True, True),
        (AdminFactory, False, False),  # pas de second facteur
        (GestionnaireFactory, True, False),  # rôle insuffisant
        (ClientFactory, True, False),
    ],
)
def test_admin_django_exige_role_admin_et_2fa(fabrique: Any, verifie: bool, autorise: bool) -> None:
    site = SiteAdminEssivivi()
    assert site.has_permission(_requete(fabrique(), verifie)) is autorise


def test_admin_django_redirige_un_admin_sans_2fa(client: Any) -> None:
    client.force_login(AdminFactory())
    reponse = client.get(f"/{settings.DJANGO_ADMIN_URL}")
    assert reponse.status_code == 302
    assert "login" in reponse["Location"]


def test_documentation_refusee_a_un_admin_sans_2fa(client: Any) -> None:
    client.force_login(AdminFactory())
    assert client.get("/api/v1/schema/").status_code == 403
