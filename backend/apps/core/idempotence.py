"""Idempotence des créations : un renvoi réseau ne crée jamais deux objets.

Le client envoie un en-tête ``Idempotency-Key`` unique par intention (UUID). La clé
est insérée dans la même transaction que l'action : un second envoi simultané attend
sur la contrainte d'unicité, puis reçoit la réponse du premier. Si l'action échoue,
la clé est annulée avec elle et peut resservir.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable
from typing import cast

from django.core.serializers.json import DjangoJSONEncoder
from django.db import IntegrityError, transaction
from rest_framework import status
from rest_framework.exceptions import ValidationError
from rest_framework.renderers import JSONRenderer
from rest_framework.request import Request
from rest_framework.response import Response

from apps.accounts.models import User
from apps.core.errors import CodeErreur, ErreurMetier
from apps.core.models import CleIdempotence

EN_TETE = "Idempotency-Key"
LONGUEUR_MAX = 64


def _empreinte(request: Request) -> str:
    corps = json.dumps(request.data, sort_keys=True, cls=DjangoJSONEncoder)
    return hashlib.sha256(f"{request.method}\n{request.path}\n{corps}".encode()).hexdigest()


def executer_idempotent(request: Request, action: Callable[[], Response]) -> Response:
    """Exécute ``action`` une seule fois par clé et par utilisateur."""
    cle = request.headers.get(EN_TETE, "").strip()
    if not cle:
        return action()
    if len(cle) > LONGUEUR_MAX:
        raise ValidationError({EN_TETE: [f"{LONGUEUR_MAX} caractères au maximum."]})

    user = cast("User", request.user)
    empreinte = _empreinte(request)
    with transaction.atomic():
        try:
            with transaction.atomic():
                entree = CleIdempotence.objects.create(user=user, cle=cle, empreinte=empreinte)
        except IntegrityError:
            return _rejouer(user, cle, empreinte)
        reponse = action()
        entree.statut_http = reponse.status_code
        entree.corps = json.loads(JSONRenderer().render(reponse.data))
        entree.save(update_fields=["statut_http", "corps"])
    return reponse


def _rejouer(user: User, cle: str, empreinte: str) -> Response:
    entree = CleIdempotence.objects.get(user=user, cle=cle)
    if entree.empreinte != empreinte:
        raise ErreurMetier(
            "Cette clé d'idempotence a déjà servi pour une autre requête.",
            code=CodeErreur.IDEMPOTENCE_CONFLIT,
            status_http=status.HTTP_422_UNPROCESSABLE_ENTITY,
        )
    return Response(entree.corps, status=entree.statut_http)
