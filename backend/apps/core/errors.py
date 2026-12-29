"""Codes d'erreur métier stables et exceptions associées.

Les codes font partie du contrat d'API : ils ne sont jamais renommés. Un code
retiré reste réservé. Le format de réponse (RFC 9457) est produit par
:mod:`apps.core.exceptions`.
"""

from __future__ import annotations

from enum import StrEnum
from typing import Any

from rest_framework import status


class CodeErreur(StrEnum):
    # --- Codes génériques, liés au protocole HTTP ---
    VALIDATION = "VALIDATION"
    REQUETE_MALFORMEE = "REQUETE_MALFORMEE"
    NON_AUTHENTIFIE = "NON_AUTHENTIFIE"
    ACCES_REFUSE = "ACCES_REFUSE"
    RESSOURCE_INTROUVABLE = "RESSOURCE_INTROUVABLE"
    METHODE_NON_AUTORISEE = "METHODE_NON_AUTORISEE"
    NON_ACCEPTABLE = "NON_ACCEPTABLE"
    TYPE_MEDIA_NON_SUPPORTE = "TYPE_MEDIA_NON_SUPPORTE"
    TROP_DE_REQUETES = "TROP_DE_REQUETES"
    SERVICE_INDISPONIBLE = "SERVICE_INDISPONIBLE"
    ERREUR_INTERNE = "ERREUR_INTERNE"
    # --- Codes métier transverses ---
    TRANSITION_INTERDITE = "TRANSITION_INTERDITE"
    IDEMPOTENCE_CONFLIT = "IDEMPOTENCE_CONFLIT"
    STOCK_INSUFFISANT = "STOCK_INSUFFISANT"
    REFUS_MAX_ATTEINT = "REFUS_MAX_ATTEINT"
    # --- Comptes et authentification ---
    IDENTIFIANTS_INVALIDES = "IDENTIFIANTS_INVALIDES"
    EMAIL_NON_VERIFIE = "EMAIL_NON_VERIFIE"
    CODE_INVALIDE = "CODE_INVALIDE"
    JETON_INVALIDE = "JETON_INVALIDE"
    DEUX_FACTEURS_OBLIGATOIRE = "DEUX_FACTEURS_OBLIGATOIRE"
    DEUX_FACTEURS_DEJA_ACTIVE = "DEUX_FACTEURS_DEJA_ACTIVE"
    DEUX_FACTEURS_NON_ACTIVE = "DEUX_FACTEURS_NON_ACTIVE"
    OPERATION_INTERDITE = "OPERATION_INTERDITE"


TITRES: dict[CodeErreur, str] = {
    CodeErreur.VALIDATION: "Données invalides",
    CodeErreur.REQUETE_MALFORMEE: "Requête malformée",
    CodeErreur.NON_AUTHENTIFIE: "Authentification requise",
    CodeErreur.ACCES_REFUSE: "Accès refusé",
    CodeErreur.RESSOURCE_INTROUVABLE: "Ressource introuvable",
    CodeErreur.METHODE_NON_AUTORISEE: "Méthode non autorisée",
    CodeErreur.NON_ACCEPTABLE: "Format de réponse non disponible",
    CodeErreur.TYPE_MEDIA_NON_SUPPORTE: "Type de contenu non supporté",
    CodeErreur.TROP_DE_REQUETES: "Trop de requêtes",
    CodeErreur.SERVICE_INDISPONIBLE: "Service temporairement indisponible",
    CodeErreur.ERREUR_INTERNE: "Erreur interne",
    CodeErreur.TRANSITION_INTERDITE: "Transition de statut interdite",
    CodeErreur.IDEMPOTENCE_CONFLIT: "Clé d'idempotence déjà utilisée",
    CodeErreur.STOCK_INSUFFISANT: "Stock insuffisant",
    CodeErreur.REFUS_MAX_ATTEINT: "Nombre maximal de refus atteint",
    CodeErreur.IDENTIFIANTS_INVALIDES: "Identifiants invalides",
    CodeErreur.EMAIL_NON_VERIFIE: "Adresse e-mail non vérifiée",
    CodeErreur.CODE_INVALIDE: "Code invalide",
    CodeErreur.JETON_INVALIDE: "Jeton invalide",
    CodeErreur.DEUX_FACTEURS_OBLIGATOIRE: "Double authentification obligatoire",
    CodeErreur.DEUX_FACTEURS_DEJA_ACTIVE: "Double authentification déjà activée",
    CodeErreur.DEUX_FACTEURS_NON_ACTIVE: "Double authentification non activée",
    CodeErreur.OPERATION_INTERDITE: "Opération interdite",
}


def type_probleme(code: CodeErreur) -> str:
    """URI ``type`` RFC 9457 associée à un code (documentée dans docs/api.md)."""
    return f"urn:essivivi:probleme:{code.value.lower().replace('_', '-')}"


class ErreurMetier(Exception):
    """Violation d'une règle métier, traduite en réponse Problem Details.

    Lever une sous-classe (ou cette classe avec un ``code``) depuis un service ;
    la vue n'a rien à intercepter.
    """

    code: CodeErreur = CodeErreur.VALIDATION
    status_http: int = status.HTTP_422_UNPROCESSABLE_ENTITY

    def __init__(
        self,
        detail: str,
        *,
        code: CodeErreur | None = None,
        status_http: int | None = None,
        extensions: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(detail)
        self.detail = detail
        if code is not None:
            self.code = code
        if status_http is not None:
            self.status_http = status_http
        self.extensions: dict[str, Any] = extensions or {}


class TransitionInterdite(ErreurMetier):
    code = CodeErreur.TRANSITION_INTERDITE
    status_http = status.HTTP_409_CONFLICT


class StockInsuffisant(ErreurMetier):
    code = CodeErreur.STOCK_INSUFFISANT
    status_http = status.HTTP_409_CONFLICT
