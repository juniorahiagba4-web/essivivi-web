"""Jetons JWT (accès 10 min, rafraîchissement 7 j) et jetons de challenge 2FA.

- Rotation à chaque rafraîchissement, l'ancien jeton part en liste noire sous
  verrou de ligne (pas de double usage concurrent).
- Réutilisation d'un jeton déjà tourné = vol probable : tous les jetons de
  l'utilisateur sont révoqués.
- ``ver`` (= ``User.version_jetons``) permet la révocation immédiate des jetons
  d'accès : la valeur est comparée à chaque requête.
- ``auth_time`` borne la durée absolue d'une session (``SESSION_DUREE_ABSOLUE``).
"""

from __future__ import annotations

import secrets
import time
from dataclasses import dataclass
from typing import Any

from django.conf import settings
from django.core import signing
from django.core.cache import cache
from django.db import transaction
from django.db.models import F
from django.utils import timezone
from rest_framework_simplejwt.exceptions import TokenBackendError
from rest_framework_simplejwt.state import token_backend
from rest_framework_simplejwt.token_blacklist.models import BlacklistedToken, OutstandingToken
from rest_framework_simplejwt.tokens import RefreshToken

from apps.accounts.models import User
from apps.audit.models import ActionAudit
from apps.audit.services import journaliser
from apps.core.errors import CodeErreur, ErreurMetier
from apps.core.logging import get_logger

logger = get_logger(__name__)

_JETON_INVALIDE = "Jeton invalide ou expiré."


class JetonInvalide(ErreurMetier):
    code = CodeErreur.JETON_INVALIDE
    status_http = 401


def emettre_jetons(user: User, *, mfa: bool, auth_time: int | None = None) -> dict[str, str]:
    """Nouvelle paire accès/rafraîchissement (enregistrée dans OutstandingToken)."""
    refresh = RefreshToken.for_user(user)
    refresh["ver"] = user.version_jetons
    refresh["role"] = user.role
    refresh["mfa"] = mfa
    refresh["auth_time"] = auth_time if auth_time is not None else int(time.time())
    return {"access": str(refresh.access_token), "refresh": str(refresh)}


def revoquer_tous_les_jetons(user: User) -> None:
    """Invalide immédiatement tous les jetons (accès et rafraîchissement) de ``user``."""
    User.objects.filter(pk=user.pk).update(version_jetons=F("version_jetons") + 1)
    user.refresh_from_db(fields=["version_jetons"])
    restants = OutstandingToken.objects.filter(
        user=user, expires_at__gt=timezone.now(), blacklistedtoken__isnull=True
    )
    BlacklistedToken.objects.bulk_create(
        [BlacklistedToken(token=jeton) for jeton in restants], ignore_conflicts=True
    )


def rafraichir_jetons(refresh_brut: str) -> dict[str, str]:
    try:
        charge: dict[str, Any] = token_backend.decode(refresh_brut, verify=True)  # type: ignore[arg-type]
    except TokenBackendError as exc:
        raise JetonInvalide(_JETON_INVALIDE) from exc
    if charge.get("token_type") != "refresh" or "jti" not in charge:
        raise JetonInvalide(_JETON_INVALIDE)

    reutilisation: User | None = None
    with transaction.atomic():
        jeton = (
            OutstandingToken.objects.select_for_update(of=("self",))
            .select_related("user")
            .filter(jti=charge["jti"])
            .first()
        )
        if jeton is None or jeton.user is None:
            raise JetonInvalide(_JETON_INVALIDE)
        user = jeton.user
        if BlacklistedToken.objects.filter(token=jeton).exists():
            reutilisation = user
        else:
            _verifier_session(user, charge)
            BlacklistedToken.objects.create(token=jeton)
            return emettre_jetons(user, mfa=bool(charge.get("mfa")), auth_time=charge["auth_time"])

    # Hors de la transaction précédente : la révocation doit persister.
    with transaction.atomic():
        revoquer_tous_les_jetons(reutilisation)
        journaliser(
            ActionAudit.JETON_REUTILISE,
            auteur=reutilisation,
            entite="User",
            entite_id=reutilisation.pk,
        )
    logger.warning("jeton_rafraichissement_reutilise", user_id=str(reutilisation.pk))
    raise JetonInvalide(_JETON_INVALIDE)


def _verifier_session(user: User, charge: dict[str, Any]) -> None:
    duree_max = settings.SESSION_DUREE_ABSOLUE.total_seconds()
    auth_time = charge.get("auth_time")
    if (
        not user.is_active
        or charge.get("ver") != user.version_jetons
        or not isinstance(auth_time, int)
        or time.time() - auth_time > duree_max
    ):
        raise JetonInvalide(_JETON_INVALIDE)


# --------------------------------------------------------------------------- challenge 2FA

_SEL_CHALLENGE = "essivivi.accounts.challenge-2fa"
DUREE_CHALLENGE_S = 300
ESSAIS_CHALLENGE_MAX = 5


@dataclass(frozen=True)
class Challenge:
    user: User
    etape: str
    nonce: str


def creer_challenge(user: User, etape: str) -> str:
    """Jeton signé (5 min) prouvant que le mot de passe a été vérifié."""
    return signing.dumps(
        {"u": str(user.pk), "v": user.version_jetons, "e": etape, "n": secrets.token_hex(16)},
        salt=_SEL_CHALLENGE,
        compress=True,
    )


def lire_challenge(jeton: str, etapes: frozenset[str]) -> Challenge:
    """Valide le jeton et décompte un essai (5 essais au plus par challenge)."""
    try:
        donnees = signing.loads(jeton, salt=_SEL_CHALLENGE, max_age=DUREE_CHALLENGE_S)
    except signing.BadSignature as exc:  # inclut SignatureExpired
        raise JetonInvalide(_JETON_INVALIDE) from exc
    if not isinstance(donnees, dict) or donnees.get("e") not in etapes:
        raise JetonInvalide(_JETON_INVALIDE)
    nonce = str(donnees.get("n", ""))
    if cache.get(f"challenge:consomme:{nonce}"):
        raise JetonInvalide(_JETON_INVALIDE)
    cle_essais = f"challenge:essais:{nonce}"
    cache.add(cle_essais, 0, DUREE_CHALLENGE_S)
    if cache.incr(cle_essais) > ESSAIS_CHALLENGE_MAX:
        raise JetonInvalide(_JETON_INVALIDE)
    user = User.objects.filter(pk=str(donnees.get("u", "")), is_active=True).first()
    if user is None or user.version_jetons != donnees.get("v"):
        raise JetonInvalide(_JETON_INVALIDE)
    return Challenge(user=user, etape=str(donnees["e"]), nonce=nonce)


def consommer_challenge(challenge: Challenge) -> None:
    """Rend le challenge inutilisable (usage unique)."""
    cache.set(f"challenge:consomme:{challenge.nonce}", 1, DUREE_CHALLENGE_S)
