"""Fixtures pytest communes à tout le backend."""

from __future__ import annotations

from collections.abc import Callable, Iterator

import pytest
from django.core.cache import cache
from rest_framework.test import APIClient

from apps.accounts.jetons import emettre_jetons
from apps.accounts.models import User


@pytest.fixture(autouse=True)
def _cache_vide() -> Iterator[None]:
    """Cache (throttling, challenges, délais de renvoi) isolé entre les tests."""
    cache.clear()
    yield
    cache.clear()


@pytest.fixture
def api_client() -> APIClient:
    return APIClient()


@pytest.fixture
def client_de() -> Callable[[User], APIClient]:
    """Client API authentifié comme ``user`` (2FA considérée comme faite)."""

    def _client(user: User) -> APIClient:
        client = APIClient()
        jetons = emettre_jetons(user, mfa=True)
        client.credentials(HTTP_AUTHORIZATION=f"Bearer {jetons['access']}")
        return client

    return _client
