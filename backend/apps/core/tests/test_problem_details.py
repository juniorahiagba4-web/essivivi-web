"""Format RFC 9457 de toutes les erreurs de l'API."""

from typing import Any

import pytest
from rest_framework.test import APIClient

pytestmark = pytest.mark.urls("apps.core.tests.urls_test")

PROBLEM_JSON = "application/problem+json"


def _verifier_enveloppe(reponse: Any, status: int, code: str) -> dict[str, Any]:
    assert reponse.status_code == status
    assert reponse["Content-Type"].startswith(PROBLEM_JSON)
    corps: dict[str, Any] = reponse.json()
    assert corps["status"] == status
    assert corps["code"] == code
    assert corps["type"].startswith("urn:essivivi:probleme:")
    assert corps["title"]
    assert corps["request_id"] == reponse["X-Request-ID"]
    return corps


def test_erreur_metier(api_client: APIClient) -> None:
    corps = _verifier_enveloppe(api_client.get("/test/metier"), 409, "STOCK_INSUFFISANT")
    assert corps["detail"] == "Stock libre insuffisant."
    assert corps["produit"] == "p1"
    assert corps["instance"] == "/test/metier"
    assert corps["type"] == "urn:essivivi:probleme:stock-insuffisant"


def test_erreur_metier_code_explicite(api_client: APIClient) -> None:
    _verifier_enveloppe(api_client.get("/test/metier-code"), 409, "REFUS_MAX_ATTEINT")


def test_validation_liste_les_champs(api_client: APIClient) -> None:
    corps = _verifier_enveloppe(api_client.get("/test/validation"), 400, "VALIDATION")
    assert len(corps["errors"]) == 1
    erreur = corps["errors"][0]
    assert erreur["champ"] == "lignes[0].quantite"
    assert erreur["code"] == "min_value"
    assert "supérieure ou égale" in erreur["message"]


def test_throttle_donne_retry_after(api_client: APIClient) -> None:
    reponse = api_client.get("/test/throttle")
    _verifier_enveloppe(reponse, 429, "TROP_DE_REQUETES")
    assert reponse["Retry-After"] == "42"


def test_erreur_inattendue_ne_divulgue_rien(api_client: APIClient) -> None:
    reponse = api_client.get("/test/inattendue")
    corps = _verifier_enveloppe(reponse, 500, "ERREUR_INTERNE")
    assert "postgres" not in reponse.content.decode()
    assert "request_id" in corps["detail"]


def test_json_malforme(api_client: APIClient) -> None:
    reponse = api_client.post("/test/x", data="{pas du json", content_type="application/json")
    _verifier_enveloppe(reponse, 400, "REQUETE_MALFORMEE")


def test_type_media_non_supporte(api_client: APIClient) -> None:
    reponse = api_client.post(
        "/test/x", data="a=1", content_type="application/x-www-form-urlencoded"
    )
    _verifier_enveloppe(reponse, 415, "TYPE_MEDIA_NON_SUPPORTE")


def test_methode_non_autorisee(api_client: APIClient) -> None:
    _verifier_enveloppe(api_client.delete("/test/x"), 405, "METHODE_NON_AUTORISEE")


def test_exceptions_django_converties(api_client: APIClient) -> None:
    _verifier_enveloppe(api_client.get("/test/http404"), 404, "RESSOURCE_INTROUVABLE")
    _verifier_enveloppe(api_client.get("/test/interdit"), 403, "ACCES_REFUSE")
