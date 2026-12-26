"""Routes racine : 404, sondes de santé, documentation, admin."""

import pytest
from django.core.cache import cache
from django.core.management import call_command
from django.db import connection
from django.test import RequestFactory, override_settings
from rest_framework.test import APIClient

from apps.core.views import erreur_500


def test_route_inconnue_renvoie_un_probleme_404(api_client: APIClient) -> None:
    reponse = api_client.get("/api/v1/inexistant")
    assert reponse.status_code == 404
    assert reponse["Content-Type"].startswith("application/problem+json")
    assert reponse.json()["code"] == "RESSOURCE_INTROUVABLE"


def test_sonde_vivante(api_client: APIClient) -> None:
    reponse = api_client.get("/api/v1/health/live")
    assert reponse.status_code == 200
    assert reponse.json() == {"statut": "ok"}


@pytest.mark.django_db
def test_sonde_prete(api_client: APIClient) -> None:
    reponse = api_client.get("/api/v1/health/ready")
    assert reponse.status_code == 200


@pytest.mark.django_db
def test_sonde_prete_signale_un_cache_defaillant(
    api_client: APIClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(cache, "get", lambda *a, **k: None)
    reponse = api_client.get("/api/v1/health/ready")
    assert reponse.status_code == 503
    assert reponse.json() == {"statut": "indisponible"}


@override_settings(API_DOCS_ENABLED=False)
def test_documentation_inexistante_si_desactivee(api_client: APIClient) -> None:
    assert api_client.get("/api/v1/schema/").status_code == 404
    assert api_client.get("/api/v1/docs/").status_code == 404


def test_documentation_refusee_aux_anonymes(api_client: APIClient) -> None:
    assert api_client.get("/api/v1/schema/").status_code in {401, 403}


def test_schema_openapi_valide(tmp_path) -> None:  # type: ignore[no-untyped-def]
    fichier = tmp_path / "openapi.yaml"
    call_command("spectacular", "--validate", "--fail-on-warn", "--file", str(fichier))
    assert "openapi: 3" in fichier.read_text(encoding="utf-8")


@pytest.mark.django_db
def test_admin_uniquement_sur_url_non_devinable(api_client: APIClient) -> None:
    assert api_client.get("/admin/").status_code == 404
    reponse = api_client.get("/gestion-test-8f3a/")
    assert reponse.status_code == 302  # redirection vers la connexion de l'admin


@pytest.mark.django_db
def test_sonde_prete_signale_une_base_indisponible(
    api_client: APIClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    def _echec() -> None:
        raise OSError("base injoignable")

    monkeypatch.setattr(connection, "cursor", _echec)
    reponse = api_client.get("/api/v1/health/ready")
    assert reponse.status_code == 503
    assert "injoignable" not in reponse.content.decode()


def test_gestionnaire_500_django_au_format_probleme() -> None:
    reponse = erreur_500(RequestFactory().get("/quelque-part"))
    assert reponse.status_code == 500
    assert reponse["Content-Type"].startswith("application/problem+json")
