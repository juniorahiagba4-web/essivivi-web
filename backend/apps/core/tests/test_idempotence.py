"""Idempotence des créations (en-tête ``Idempotency-Key``)."""

from __future__ import annotations

from typing import Any

import pytest
from rest_framework.exceptions import ValidationError
from rest_framework.parsers import JSONParser
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.test import APIRequestFactory

from apps.accounts.models import User
from apps.accounts.tests.factories import ClientFactory
from apps.core.errors import CodeErreur, ErreurMetier
from apps.core.idempotence import executer_idempotent

pytestmark = pytest.mark.django_db


class _Action:
    def __init__(self, echecs: int = 0) -> None:
        self.appels = 0
        self.echecs = echecs

    def __call__(self) -> Response:
        self.appels += 1
        if self.appels <= self.echecs:
            raise ErreurMetier("Refus.")
        return Response({"numero": self.appels}, status=201)


def _requete(user: User, corps: dict[str, Any], cle: str | None = None) -> Request:
    entetes: dict[str, Any] = {} if cle is None else {"HTTP_IDEMPOTENCY_KEY": cle}
    brute = APIRequestFactory().post("/api/v1/essai/", corps, format="json", **entetes)
    requete = Request(brute, parsers=[JSONParser()])
    requete.user = user
    return requete


def test_sans_en_tete_l_action_est_toujours_executee() -> None:
    user, action = ClientFactory(), _Action()
    for _ in range(2):
        executer_idempotent(_requete(user, {"a": 1}), action)
    assert action.appels == 2


def test_meme_cle_meme_corps_rejoue_la_reponse() -> None:
    user, action = ClientFactory(), _Action()
    premiere = executer_idempotent(_requete(user, {"a": 1, "b": 2}, "cle-1"), action)
    seconde = executer_idempotent(_requete(user, {"b": 2, "a": 1}, "cle-1"), action)
    assert action.appels == 1
    assert (seconde.status_code, seconde.data) == (premiere.status_code, premiere.data)
    assert (seconde.status_code, seconde.data) == (201, {"numero": 1})


def test_meme_cle_autre_corps_est_refuse() -> None:
    user, action = ClientFactory(), _Action()
    executer_idempotent(_requete(user, {"a": 1}, "cle-1"), action)
    with pytest.raises(ErreurMetier) as erreur:
        executer_idempotent(_requete(user, {"a": 2}, "cle-1"), action)
    assert erreur.value.code == CodeErreur.IDEMPOTENCE_CONFLIT
    assert erreur.value.status_http == 422
    assert action.appels == 1


def test_une_action_en_echec_libere_la_cle() -> None:
    user, action = ClientFactory(), _Action(echecs=1)
    with pytest.raises(ErreurMetier):
        executer_idempotent(_requete(user, {"a": 1}, "cle-1"), action)
    reponse = executer_idempotent(_requete(user, {"a": 1}, "cle-1"), action)
    assert (action.appels, reponse.status_code) == (2, 201)


def test_la_cle_est_propre_a_chaque_utilisateur() -> None:
    action = _Action()
    executer_idempotent(_requete(ClientFactory(), {"a": 1}, "cle-1"), action)
    executer_idempotent(_requete(ClientFactory(), {"a": 1}, "cle-1"), action)
    assert action.appels == 2


def test_cle_trop_longue_refusee() -> None:
    action = _Action()
    with pytest.raises(ValidationError):
        executer_idempotent(_requete(ClientFactory(), {}, "x" * 65), action)
    assert action.appels == 0
