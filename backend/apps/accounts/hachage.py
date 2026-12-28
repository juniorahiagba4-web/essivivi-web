"""Génération et empreinte des secrets courts (codes, jetons de lien).

Ces secrets ont une entropie suffisante ou une durée de vie et un nombre
d'essais bornés : une empreinte HMAC-SHA256 (clé dérivée de ``SECRET_KEY``)
suffit et permet une recherche directe en base. Les mots de passe, eux,
passent par Argon2 (``PASSWORD_HASHERS``).
"""

from __future__ import annotations

import hmac
import secrets

from django.utils.crypto import salted_hmac

_SEL = "essivivi.accounts.secret"
# Alphabet des codes de secours, sans caractères ambigus (0/O, 1/I/L).
_ALPHABET_SECOURS = "23456789ABCDEFGHJKMNPQRSTUVWXYZ"


def empreinte(valeur: str) -> str:
    return salted_hmac(_SEL, valeur, algorithm="sha256").hexdigest()


def correspond(valeur: str, empreinte_attendue: str) -> bool:
    return hmac.compare_digest(empreinte(valeur), empreinte_attendue)


def code_numerique(chiffres: int = 6) -> str:
    return str(secrets.randbelow(10**chiffres)).zfill(chiffres)


def jeton_lien() -> str:
    return secrets.token_urlsafe(32)


def code_secours() -> str:
    """Code « XXXX-XXXX » (≈ 40 bits)."""
    brut = "".join(secrets.choice(_ALPHABET_SECOURS) for _ in range(8))
    return f"{brut[:4]}-{brut[4:]}"


def normaliser_code_secours(code: str) -> str:
    return "".join(c for c in code.upper() if c.isalnum())
