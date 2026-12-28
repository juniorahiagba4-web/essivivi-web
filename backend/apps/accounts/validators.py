"""Validateurs : complexité des mots de passe, normalisation des identifiants."""

from __future__ import annotations

import re

from django.core.exceptions import ValidationError

from apps.accounts.models import REGEX_TELEPHONE

INDICATIF_TOGO = "+228"
_LONGUEUR_LOCALE_TOGO = 8
_SEPARATEURS = re.compile(r"[\s.\-()]")


class ComplexiteMotDePasseValidator:
    """Au moins 3 familles de caractères parmi minuscules, majuscules, chiffres,
    symboles — sauf pour les phrases de passe longues (≥ ``longueur_phrase``),
    plus sûres et plus faciles à retenir (recommandation NIST SP 800-63B)."""

    def __init__(self, familles_min: int = 3, longueur_phrase: int = 20) -> None:
        self.familles_min = familles_min
        self.longueur_phrase = longueur_phrase

    def validate(self, password: str, user: object | None = None) -> None:
        if len(password) >= self.longueur_phrase:
            return
        familles = sum(
            (
                any(c.islower() for c in password),
                any(c.isupper() for c in password),
                any(c.isdigit() for c in password),
                any(not c.isalnum() for c in password),
            )
        )
        if familles < self.familles_min:
            raise ValidationError(self.get_help_text(), code="password_too_simple")

    def get_help_text(self) -> str:
        return (
            f"Le mot de passe doit mélanger au moins {self.familles_min} types de caractères "
            f"(minuscules, majuscules, chiffres, symboles), ou compter au moins "
            f"{self.longueur_phrase} caractères."
        )


def normaliser_telephone(valeur: str) -> str:
    """Normalise au format E.164. Un numéro local à 8 chiffres est togolais.

    Lève ``ValidationError`` si le résultat n'est pas un numéro E.164 valide.
    """
    numero = _SEPARATEURS.sub("", valeur.strip())
    if numero.startswith("00"):
        numero = "+" + numero[2:]
    elif numero.isdigit() and len(numero) == _LONGUEUR_LOCALE_TOGO:
        numero = INDICATIF_TOGO + numero
    if not re.fullmatch(REGEX_TELEPHONE, numero):
        raise ValidationError("Numéro de téléphone invalide.", code="telephone_invalide")
    return numero


def normaliser_identifiant(identifiant: str) -> tuple[str, str] | None:
    """Retourne ``("email", valeur)`` ou ``("telephone", valeur)``, ou ``None``."""
    brut = identifiant.strip()
    if "@" in brut:
        return ("email", brut.lower())
    try:
        return ("telephone", normaliser_telephone(brut))
    except ValidationError:
        return None
