"""Identifiant de corrélation et en-têtes de sécurité."""

import re

import pytest
from rest_framework.test import APIClient

from apps.core.middleware import CSP_API, PERMISSIONS_POLICY

URL = "/api/v1/health/live"


def test_request_id_genere(api_client: APIClient) -> None:
    reponse = api_client.get(URL)
    assert re.fullmatch(r"[0-9a-f]{32}", reponse["X-Request-ID"])


def test_request_id_entrant_bien_forme_reutilise(api_client: APIClient) -> None:
    reponse = api_client.get(URL, HTTP_X_REQUEST_ID="bff-1234-abcd")
    assert reponse["X-Request-ID"] == "bff-1234-abcd"


@pytest.mark.parametrize("valeur", ["court", "a" * 65, "abc\ninjection-log", "<script>xx"])
def test_request_id_entrant_malforme_remplace(api_client: APIClient, valeur: str) -> None:
    reponse = api_client.get(URL, HTTP_X_REQUEST_ID=valeur)
    assert reponse["X-Request-ID"] != valeur


def test_entetes_de_securite_sur_l_api(api_client: APIClient) -> None:
    reponse = api_client.get(URL)
    assert reponse["Content-Security-Policy"] == CSP_API
    assert reponse["Permissions-Policy"] == PERMISSIONS_POLICY
    assert reponse["X-Content-Type-Options"] == "nosniff"
    assert reponse["Referrer-Policy"] == "strict-origin-when-cross-origin"
    assert reponse["X-Frame-Options"] == "DENY"
    assert reponse["Cache-Control"] == "no-store"


@pytest.mark.django_db
def test_csp_des_pages_internes(api_client: APIClient) -> None:
    reponse = api_client.get("/gestion-test-8f3a/login/")
    assert "script-src 'self'" in reponse["Content-Security-Policy"]
    assert "frame-ancestors 'none'" in reponse["Content-Security-Policy"]


def test_cors_refuse_une_origine_inconnue(api_client: APIClient) -> None:
    reponse = api_client.get(URL, HTTP_ORIGIN="https://malveillant.example")
    assert "Access-Control-Allow-Origin" not in reponse


def test_cors_accepte_le_front(api_client: APIClient) -> None:
    reponse = api_client.get(URL, HTTP_ORIGIN="http://localhost:3000")
    assert reponse["Access-Control-Allow-Origin"] == "http://localhost:3000"
