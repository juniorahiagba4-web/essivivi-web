"""Journaux structurés (JSON) sans secret ni donnée personnelle en clair.

Le processeur :func:`masquer_donnees_sensibles` s'applique à tous les
événements, qu'ils viennent de ``structlog`` ou du module ``logging`` standard.
"""

from __future__ import annotations

import re
from collections.abc import Mapping, MutableMapping
from typing import Any

import structlog
from structlog.types import EventDict, Processor

MASQUE = "[MASQUÉ]"

# Clés dont la valeur est toujours masquée, quelle que soit sa forme.
_CLES_SENSIBLES = re.compile(
    r"(pass(word|wd)?|mot_de_passe|secret|token|jeton|authorization|cookie|"
    r"session|otp|totp|code_\w+|\w+_code|api[_-]?key|signature|ticket|refresh|access|"
    r"email|e_mail|telephone|phone|adresse|address|latitude|longitude)",
    re.IGNORECASE,
)

# Valeurs reconnaissables masquées même sous une clé anodine.
_EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
_TELEPHONE = re.compile(r"(?<!\d)\+?\d[\d \-.]{7,}\d(?!\d)")
_BEARER = re.compile(r"(Bearer|Basic)\s+[A-Za-z0-9._~+/=-]+", re.IGNORECASE)
_JWT = re.compile(r"eyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+")

# Champs techniques produits par structlog, jamais masqués.
_CLES_TECHNIQUES = frozenset(
    {"event", "level", "logger", "timestamp", "request_id", "exc_info", "status_code"}
)

_PROFONDEUR_MAX = 5


def _masquer_texte(valeur: str) -> str:
    valeur = _JWT.sub(MASQUE, valeur)
    valeur = _BEARER.sub(MASQUE, valeur)
    valeur = _EMAIL.sub(MASQUE, valeur)
    return _TELEPHONE.sub(MASQUE, valeur)


def _masquer(valeur: Any, profondeur: int = 0) -> Any:
    if profondeur > _PROFONDEUR_MAX:
        return MASQUE
    if isinstance(valeur, str):
        return _masquer_texte(valeur)
    if isinstance(valeur, Mapping):
        return {
            cle: (
                MASQUE
                if isinstance(cle, str) and _CLES_SENSIBLES.search(cle)
                else _masquer(val, profondeur + 1)
            )
            for cle, val in valeur.items()
        }
    if isinstance(valeur, list | tuple | set):
        return [_masquer(v, profondeur + 1) for v in valeur]
    return valeur


def masquer_donnees_sensibles(
    _logger: Any, _methode: str, evenement: EventDict
) -> MutableMapping[str, Any]:
    """Processeur structlog : masque secrets, jetons et données personnelles."""
    for cle in list(evenement.keys()):
        if cle in _CLES_TECHNIQUES:
            if cle == "event" and isinstance(evenement[cle], str):
                evenement[cle] = _masquer_texte(evenement[cle])
            continue
        if _CLES_SENSIBLES.search(cle):
            evenement[cle] = MASQUE
        else:
            evenement[cle] = _masquer(evenement[cle])
    return evenement


def _processeurs_communs() -> list[Processor]:
    return [
        structlog.contextvars.merge_contextvars,
        structlog.stdlib.add_log_level,
        structlog.stdlib.add_logger_name,
        structlog.processors.TimeStamper(fmt="iso", utc=True),
        structlog.processors.StackInfoRenderer(),
        structlog.processors.format_exc_info,
        masquer_donnees_sensibles,
    ]


def configurer_structlog() -> None:
    """Configure structlog ; le rendu (JSON ou console) est fait par le formatter."""
    structlog.configure(
        processors=[
            structlog.stdlib.filter_by_level,
            *_processeurs_communs(),
            structlog.stdlib.ProcessorFormatter.wrap_for_formatter,
        ],
        logger_factory=structlog.stdlib.LoggerFactory(),
        wrapper_class=structlog.stdlib.BoundLogger,
        cache_logger_on_first_use=True,
    )


def formatter_structlog(*, json: bool = True) -> dict[str, Any]:
    """Configuration ``logging.config`` du formatter commun (JSON ou console)."""
    rendu: Processor = (
        structlog.processors.JSONRenderer(ensure_ascii=False)
        if json
        else structlog.dev.ConsoleRenderer(colors=False)
    )
    return {
        "()": structlog.stdlib.ProcessorFormatter,
        "foreign_pre_chain": _processeurs_communs(),
        "processors": [structlog.stdlib.ProcessorFormatter.remove_processors_meta, rendu],
    }


def get_logger(nom: str) -> structlog.stdlib.BoundLogger:
    """Raccourci typé pour obtenir un logger structuré."""
    logger: structlog.stdlib.BoundLogger = structlog.get_logger(nom)
    return logger


__all__ = [
    "MASQUE",
    "configurer_structlog",
    "formatter_structlog",
    "get_logger",
    "masquer_donnees_sensibles",
]
