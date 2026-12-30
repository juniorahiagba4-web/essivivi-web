"""Logique métier des comptes : inscription, connexion, 2FA, mots de passe, gestion.

Principes de sécurité appliqués partout ici :
- pas d'énumération : mêmes réponses, même coût de hachage, que le compte
  existe ou non ; les e-mails partent en différé (Celery, après commit) ;
- tout secret (code, jeton) est généré par ``secrets`` et stocké en empreinte ;
- toute action sensible est journalisée (``JournalAudit``) sans donnée personnelle ;
- toute révocation passe par :func:`apps.accounts.jetons.revoquer_tous_les_jetons`.
"""

from __future__ import annotations

from base64 import b32encode
from dataclasses import dataclass, field
from datetime import timedelta
from typing import Any

from django.conf import settings
from django.contrib.auth.hashers import make_password
from django.contrib.auth.password_validation import validate_password
from django.core.cache import cache
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import IntegrityError, transaction
from django.http import HttpRequest
from django.utils import timezone
from django_otp.plugins.otp_totp.models import TOTPDevice
from rest_framework import status
from rest_framework.exceptions import ValidationError
from rest_framework.request import Request

from apps.accounts import emails, hachage
from apps.accounts.jetons import (
    consommer_challenge,
    creer_challenge,
    emettre_jetons,
    lire_challenge,
    revoquer_tous_les_jetons,
)
from apps.accounts.models import (
    ROLES_STAFF,
    ClientProfile,
    CodeSecours,
    CodeVerificationEmail,
    JetonUsageUnique,
    LivreurProfile,
    ObjetJeton,
    Role,
    StaffProfile,
    User,
)
from apps.accounts.validators import normaliser_identifiant
from apps.audit.models import ActionAudit
from apps.audit.services import journaliser
from apps.core.errors import CodeErreur, ErreurMetier
from apps.core.logging import get_logger
from apps.inventory.services import emplacement_de, reevaluer_alertes

logger = get_logger(__name__)

Requete = Request | HttpRequest | None

EMAIL_SYSTEME = "systeme@essivivi.invalid"

DUREE_CODE_EMAIL = timedelta(minutes=10)
ESSAIS_CODE_EMAIL = 5
DUREE_JETON = {
    ObjetJeton.REINITIALISATION: timedelta(minutes=30),
    ObjetJeton.ACTIVATION: timedelta(hours=72),
}
NB_CODES_SECOURS = 10
LONGUEUR_CODE_TOTP = 6
DELAI_RENVOI_S = 60  # entre deux e-mails du même type pour un même compte

ETAPE_2FA = "2FA"
ETAPE_ACTIVATION_2FA = "ACTIVATION_2FA"

_IDENTIFIANTS_INVALIDES = "Identifiants invalides."


class IdentifiantsInvalides(ErreurMetier):
    code = CodeErreur.IDENTIFIANTS_INVALIDES
    status_http = status.HTTP_401_UNAUTHORIZED


class CodeInvalide(ErreurMetier):
    code = CodeErreur.CODE_INVALIDE
    status_http = status.HTTP_400_BAD_REQUEST


class LienInvalide(ErreurMetier):
    code = CodeErreur.JETON_INVALIDE
    status_http = status.HTTP_400_BAD_REQUEST


class OperationInterdite(ErreurMetier):
    code = CodeErreur.OPERATION_INTERDITE
    status_http = status.HTTP_409_CONFLICT


# =========================================================================== outils


def _hachage_factice(mot_de_passe: str) -> None:
    """Même coût qu'une vérification réelle (pas d'énumération par le temps)."""
    User().set_password(mot_de_passe)


def _premier_envoi(cle: str) -> bool:
    """Vrai au plus une fois par ``DELAI_RENVOI_S`` pour ``cle`` (anti-bombardement)."""
    return bool(cache.add(f"renvoi:{cle}", 1, DELAI_RENVOI_S))


def _valider_mot_de_passe(mot_de_passe: str, user: User, champ: str) -> None:
    try:
        validate_password(mot_de_passe, user)
    except DjangoValidationError as exc:
        raise ValidationError({champ: list(exc.messages)}) from exc


def utilisateur_systeme() -> User:
    """Auteur des actions automatiques (Q8), créé par migration (recréé si absent,
    par exemple après le vidage d'une base de test transactionnelle)."""
    user, _ = User.objects.get_or_create(
        email=EMAIL_SYSTEME,
        defaults={
            "prenom": "Système",
            "nom": "ESSIVIVI",
            "role": Role.SYSTEME,
            "is_active": False,
            "email_verifie": True,
            "password": make_password(None),
        },
    )
    return user


def a_deux_facteurs(user: User) -> bool:
    return bool(TOTPDevice.objects.filter(user=user, confirmed=True).exists())


# =========================================================================== inscription


@dataclass(frozen=True)
class DonneesInscription:
    email: str
    mot_de_passe: str
    prenom: str
    nom: str
    telephone: str | None = None
    profil: dict[str, Any] = field(default_factory=dict)


def inscrire_client(donnees: DonneesInscription, requete: Requete = None) -> None:
    """Crée un compte client non vérifié et envoie le code. Réponse identique
    dans tous les cas : l'appelant ne doit rien déduire du résultat."""
    email = donnees.email.strip().lower()
    existant = User.objects.filter(email=email).first()
    if existant is not None:
        _hachage_factice(donnees.mot_de_passe)
        if existant.role == Role.CLIENT and existant.is_active and not existant.email_verifie:
            _envoyer_code_verification(existant)
        elif _premier_envoi(f"inscription:{existant.pk}"):
            emails.tentative_inscription_existante(email)
        return
    if donnees.telephone and User.objects.filter(telephone=donnees.telephone).exists():
        _hachage_factice(donnees.mot_de_passe)
        emails.inscription_impossible(email)
        return
    try:
        with transaction.atomic():
            user = User.objects.create_user(
                email,
                donnees.mot_de_passe,
                prenom=donnees.prenom,
                nom=donnees.nom,
                telephone=donnees.telephone,
                role=Role.CLIENT,
            )
            ClientProfile.objects.create(user=user, **donnees.profil)
            journaliser(
                ActionAudit.INSCRIPTION,
                auteur=user,
                entite="User",
                entite_id=user.pk,
                requete=requete,
            )
            _envoyer_code_verification(user)
    except IntegrityError:  # inscription concurrente avec la même adresse ou le même numéro
        logger.info("inscription_concurrente")


def _envoyer_code_verification(user: User) -> None:
    if not _premier_envoi(f"code-email:{user.pk}"):
        return
    maintenant = timezone.now()
    CodeVerificationEmail.objects.filter(user=user, utilise_le__isnull=True).update(
        expire_le=maintenant
    )
    code = hachage.code_numerique(6)
    CodeVerificationEmail.objects.create(
        user=user, code_hash=hachage.empreinte(code), expire_le=maintenant + DUREE_CODE_EMAIL
    )
    emails.code_verification(user.email, code)


def renvoyer_code_verification(email: str) -> None:
    user = User.objects.filter(
        email=email.strip().lower(), is_active=True, email_verifie=False, role=Role.CLIENT
    ).first()
    if user is not None:
        _envoyer_code_verification(user)


def verifier_email(email: str, code: str, requete: Requete = None) -> None:
    erreur = CodeInvalide("Code invalide ou expiré.")
    user = User.objects.filter(email=email.strip().lower(), is_active=True).first()
    if user is None or user.email_verifie:
        raise erreur
    valide = False
    with transaction.atomic():
        actif = (
            CodeVerificationEmail.objects.select_for_update()
            .filter(user=user, utilise_le__isnull=True, expire_le__gt=timezone.now())
            .order_by("-cree_le")
            .first()
        )
        if actif is None or actif.essais >= ESSAIS_CODE_EMAIL:
            raise erreur
        if hachage.correspond(code, actif.code_hash):
            valide = True
            actif.utilise_le = timezone.now()
            actif.save(update_fields=["utilise_le"])
            user.email_verifie = True
            user.save(update_fields=["email_verifie"])
            journaliser(
                ActionAudit.EMAIL_VERIFIE,
                auteur=user,
                entite="User",
                entite_id=user.pk,
                requete=requete,
            )
        else:
            actif.essais += 1  # persisté : l'exception est levée après le commit
            actif.save(update_fields=["essais"])
    if not valide:
        raise erreur


# =========================================================================== connexion


@dataclass(frozen=True)
class ResultatConnexion:
    statut: str  # CONNECTE | DEUX_FACTEURS_REQUIS | DEUX_FACTEURS_A_ACTIVER
    jetons: dict[str, str] | None = None
    jeton_challenge: str | None = None
    codes_secours: list[str] | None = None


def connecter(identifiant: str, mot_de_passe: str, requete: Requete = None) -> ResultatConnexion:
    normalise = normaliser_identifiant(identifiant)
    user = User.objects.filter(**{normalise[0]: normalise[1]}).first() if normalise else None
    if user is None or user.role == Role.SYSTEME:
        _hachage_factice(mot_de_passe)
        raise IdentifiantsInvalides(_IDENTIFIANTS_INVALIDES)
    if user.est_verrouille():
        _hachage_factice(mot_de_passe)
        raise IdentifiantsInvalides(_IDENTIFIANTS_INVALIDES)
    if not user.check_password(mot_de_passe):
        _enregistrer_echec(user, requete)
        raise IdentifiantsInvalides(_IDENTIFIANTS_INVALIDES)
    if not user.is_active:
        raise IdentifiantsInvalides(_IDENTIFIANTS_INVALIDES)
    # Le mot de passe est correct : les messages suivants ne révèlent rien à un tiers.
    if not user.email_verifie:
        raise ErreurMetier(
            "Adresse e-mail non vérifiée : saisissez le code reçu par e-mail.",
            code=CodeErreur.EMAIL_NON_VERIFIE,
            status_http=status.HTTP_403_FORBIDDEN,
        )
    if user.echecs_connexion or user.verrouille_jusqua:
        User.objects.filter(pk=user.pk).update(echecs_connexion=0, verrouille_jusqua=None)
    if a_deux_facteurs(user):
        return ResultatConnexion(
            "DEUX_FACTEURS_REQUIS", jeton_challenge=creer_challenge(user, ETAPE_2FA)
        )
    if user.est_staff:
        return ResultatConnexion(
            "DEUX_FACTEURS_A_ACTIVER", jeton_challenge=creer_challenge(user, ETAPE_ACTIVATION_2FA)
        )
    return ResultatConnexion(
        "CONNECTE", jetons=_finaliser_connexion(user, mfa=False, requete=requete)
    )


def _enregistrer_echec(user: User, requete: Requete) -> None:
    seuil = settings.AUTH_SEUIL_VERROUILLAGE
    with transaction.atomic():
        verrouille = User.objects.select_for_update().get(pk=user.pk)
        verrouille.echecs_connexion += 1
        echecs = verrouille.echecs_connexion
        if echecs >= seuil:
            duree = min(
                settings.AUTH_VERROUILLAGE_BASE_S * 2 ** (echecs - seuil),
                settings.AUTH_VERROUILLAGE_MAX_S,
            )
            verrouille.verrouille_jusqua = timezone.now() + timedelta(seconds=duree)
        verrouille.save(update_fields=["echecs_connexion", "verrouille_jusqua"])
        journaliser(
            ActionAudit.CONNEXION_ECHEC,
            auteur=user,
            entite="User",
            entite_id=user.pk,
            details={"echecs": echecs},
            requete=requete,
        )
        if echecs == seuil:
            journaliser(
                ActionAudit.COMPTE_VERROUILLE,
                auteur=user,
                entite="User",
                entite_id=user.pk,
                requete=requete,
            )
            emails.compte_verrouille(user.email)


def _finaliser_connexion(user: User, *, mfa: bool, requete: Requete) -> dict[str, str]:
    user.last_login = timezone.now()
    user.save(update_fields=["last_login"])
    journaliser(
        ActionAudit.CONNEXION,
        auteur=user,
        entite="User",
        entite_id=user.pk,
        details={"mfa": mfa},
        requete=requete,
    )
    return emettre_jetons(user, mfa=mfa)


def verifier_second_facteur(
    jeton_challenge: str, code: str, requete: Requete = None
) -> ResultatConnexion:
    challenge = lire_challenge(jeton_challenge, frozenset({ETAPE_2FA}))
    if not _verifier_code_2fa(challenge.user, code, requete, secours_autorise=True):
        raise CodeInvalide("Code invalide.")
    consommer_challenge(challenge)
    jetons = _finaliser_connexion(challenge.user, mfa=True, requete=requete)
    return ResultatConnexion("CONNECTE", jetons=jetons)


def deconnecter(user: User, requete: Requete = None) -> None:
    """Révoque tous les jetons de l'utilisateur (tous appareils)."""
    with transaction.atomic():
        revoquer_tous_les_jetons(user)
        journaliser(
            ActionAudit.DECONNEXION, auteur=user, entite="User", entite_id=user.pk, requete=requete
        )


# =========================================================================== 2FA


def _verifier_code_2fa(user: User, code: str, requete: Requete, *, secours_autorise: bool) -> bool:
    code = code.strip().replace(" ", "")
    if code.isdigit() and len(code) == LONGUEUR_CODE_TOTP:
        appareil = TOTPDevice.objects.filter(user=user, confirmed=True).first()
        return appareil is not None and bool(appareil.verify_token(code))
    if not secours_autorise:
        return False
    empreinte = hachage.empreinte(hachage.normaliser_code_secours(code))
    utilises = CodeSecours.objects.filter(
        user=user, code_hash=empreinte, utilise_le__isnull=True
    ).update(utilise_le=timezone.now())
    if utilises:
        restants = CodeSecours.objects.filter(user=user, utilise_le__isnull=True).count()
        journaliser(
            ActionAudit.CODE_SECOURS_UTILISE,
            auteur=user,
            entite="User",
            entite_id=user.pk,
            details={"restants": restants},
            requete=requete,
        )
    return bool(utilises)


def _preparer_totp(user: User) -> dict[str, str]:
    if a_deux_facteurs(user):
        raise ErreurMetier(
            "La double authentification est déjà activée.",
            code=CodeErreur.DEUX_FACTEURS_DEJA_ACTIVE,
            status_http=status.HTTP_409_CONFLICT,
        )
    TOTPDevice.objects.filter(user=user, confirmed=False).delete()
    appareil = TOTPDevice.objects.create(
        user=user, name="Application d'authentification", confirmed=False
    )
    return {"secret": b32encode(appareil.bin_key).decode(), "otpauth_uri": appareil.config_url}


def _confirmer_totp(user: User, code: str, requete: Requete) -> list[str]:
    appareil = TOTPDevice.objects.filter(user=user, confirmed=False).order_by("-id").first()
    if appareil is None:
        raise ErreurMetier(
            "Aucune activation de double authentification en cours.",
            code=CodeErreur.DEUX_FACTEURS_NON_ACTIVE,
            status_http=status.HTTP_409_CONFLICT,
        )
    if not (code.isdigit() and appareil.verify_token(code)):
        raise CodeInvalide("Code invalide.")
    with transaction.atomic():
        appareil.confirmed = True
        appareil.save(update_fields=["confirmed"])
        if user.est_staff:
            StaffProfile.objects.update_or_create(
                user=user, defaults={"deux_facteurs_active_le": timezone.now()}
            )
        codes = _generer_codes_secours(user)
        journaliser(
            ActionAudit.DEUX_FACTEURS_ACTIVE,
            auteur=user,
            entite="User",
            entite_id=user.pk,
            requete=requete,
        )
    return codes


def _generer_codes_secours(user: User) -> list[str]:
    CodeSecours.objects.filter(user=user).delete()
    codes = {hachage.code_secours() for _ in range(NB_CODES_SECOURS * 2)}
    retenus = sorted(codes)[:NB_CODES_SECOURS]
    CodeSecours.objects.bulk_create(
        [
            CodeSecours(user=user, code_hash=hachage.empreinte(hachage.normaliser_code_secours(c)))
            for c in retenus
        ]
    )
    return retenus


def demarrer_activation_2fa(jeton_challenge: str) -> dict[str, str]:
    """Premier login staff : génère le secret TOTP à scanner."""
    challenge = lire_challenge(jeton_challenge, frozenset({ETAPE_ACTIVATION_2FA}))
    return _preparer_totp(challenge.user)


def confirmer_activation_2fa(
    jeton_challenge: str, code: str, requete: Requete = None
) -> ResultatConnexion:
    """Premier login staff : confirme le TOTP, délivre les codes de secours et les jetons."""
    challenge = lire_challenge(jeton_challenge, frozenset({ETAPE_ACTIVATION_2FA}))
    codes = _confirmer_totp(challenge.user, code, requete)
    consommer_challenge(challenge)
    jetons = _finaliser_connexion(challenge.user, mfa=True, requete=requete)
    return ResultatConnexion("CONNECTE", jetons=jetons, codes_secours=codes)


def demarrer_2fa(user: User) -> dict[str, str]:
    return _preparer_totp(user)


def confirmer_2fa(user: User, code: str, requete: Requete = None) -> list[str]:
    return _confirmer_totp(user, code, requete)


def desactiver_2fa(user: User, mot_de_passe: str, code: str, requete: Requete = None) -> None:
    if user.est_staff:
        raise ErreurMetier(
            "La double authentification est obligatoire pour ce rôle.",
            code=CodeErreur.DEUX_FACTEURS_OBLIGATOIRE,
            status_http=status.HTTP_403_FORBIDDEN,
        )
    if not a_deux_facteurs(user):
        raise ErreurMetier(
            "La double authentification n'est pas activée.",
            code=CodeErreur.DEUX_FACTEURS_NON_ACTIVE,
            status_http=status.HTTP_409_CONFLICT,
        )
    if not user.check_password(mot_de_passe) or not _verifier_code_2fa(
        user, code, requete, secours_autorise=False
    ):
        raise CodeInvalide("Mot de passe ou code invalide.")
    with transaction.atomic():
        _supprimer_2fa(user)
        journaliser(
            ActionAudit.DEUX_FACTEURS_DESACTIVE,
            auteur=user,
            entite="User",
            entite_id=user.pk,
            requete=requete,
        )


def regenerer_codes_secours(user: User, code: str, requete: Requete = None) -> list[str]:
    if not a_deux_facteurs(user):
        raise ErreurMetier(
            "La double authentification n'est pas activée.",
            code=CodeErreur.DEUX_FACTEURS_NON_ACTIVE,
            status_http=status.HTTP_409_CONFLICT,
        )
    if not _verifier_code_2fa(user, code, requete, secours_autorise=False):
        raise CodeInvalide("Code invalide.")
    with transaction.atomic():
        codes = _generer_codes_secours(user)
        journaliser(
            ActionAudit.CODES_SECOURS_REGENERES,
            auteur=user,
            entite="User",
            entite_id=user.pk,
            requete=requete,
        )
    return codes


def _supprimer_2fa(user: User) -> None:
    TOTPDevice.objects.filter(user=user).delete()
    CodeSecours.objects.filter(user=user).delete()
    StaffProfile.objects.filter(user=user).update(deux_facteurs_active_le=None)


# =========================================================================== mots de passe


def _creer_jeton(user: User, objet: ObjetJeton) -> str:
    maintenant = timezone.now()
    JetonUsageUnique.objects.filter(user=user, objet=objet, utilise_le__isnull=True).update(
        expire_le=maintenant
    )
    jeton = hachage.jeton_lien()
    JetonUsageUnique.objects.create(
        user=user,
        objet=objet,
        jeton_hash=hachage.empreinte(jeton),
        cree_le=maintenant,
        expire_le=maintenant + DUREE_JETON[objet],
    )
    return jeton


def demander_reinitialisation(email: str, requete: Requete = None) -> None:
    user = (
        User.objects.filter(email=email.strip().lower(), is_active=True)
        .exclude(role=Role.SYSTEME)
        .first()
    )
    if user is None or not _premier_envoi(f"reinit:{user.pk}"):
        return
    with transaction.atomic():
        jeton = _creer_jeton(user, ObjetJeton.REINITIALISATION)
        journaliser(
            ActionAudit.MDP_REINITIALISATION_DEMANDEE,
            auteur=user,
            entite="User",
            entite_id=user.pk,
            requete=requete,
        )
        emails.lien_reinitialisation(user.email, jeton)


def utiliser_jeton(
    jeton: str, objet: ObjetJeton, nouveau_mot_de_passe: str, requete: Requete = None
) -> None:
    """Réinitialisation (30 min) ou activation (72 h) : définit le mot de passe."""
    with transaction.atomic():
        ligne = (
            JetonUsageUnique.objects.select_for_update()
            .select_related("user")
            .filter(jeton_hash=hachage.empreinte(jeton), objet=objet)
            .first()
        )
        if (
            ligne is None
            or ligne.utilise_le is not None
            or ligne.expire_le <= timezone.now()
            or not ligne.user.is_active
        ):
            raise LienInvalide("Lien invalide ou expiré : faites une nouvelle demande.")
        user = ligne.user
        _valider_mot_de_passe(nouveau_mot_de_passe, user, "mot_de_passe")
        user.set_password(nouveau_mot_de_passe)
        user.email_verifie = True  # l'accès à la boîte aux lettres est prouvé
        user.echecs_connexion = 0
        user.verrouille_jusqua = None
        user.save(
            update_fields=["password", "email_verifie", "echecs_connexion", "verrouille_jusqua"]
        )
        ligne.utilise_le = timezone.now()
        ligne.save(update_fields=["utilise_le"])
        revoquer_tous_les_jetons(user)
        action = (
            ActionAudit.MDP_REINITIALISE
            if objet == ObjetJeton.REINITIALISATION
            else ActionAudit.COMPTE_ACTIVE
        )
        journaliser(action, auteur=user, entite="User", entite_id=user.pk, requete=requete)
        if objet == ObjetJeton.REINITIALISATION:
            emails.mot_de_passe_modifie(user.email)


def changer_mot_de_passe(user: User, actuel: str, nouveau: str, requete: Requete = None) -> None:
    if not user.check_password(actuel):
        raise ValidationError({"mot_de_passe_actuel": ["Mot de passe actuel incorrect."]})
    _valider_mot_de_passe(nouveau, user, "nouveau_mot_de_passe")
    with transaction.atomic():
        user.set_password(nouveau)
        user.save(update_fields=["password"])
        revoquer_tous_les_jetons(user)
        journaliser(
            ActionAudit.MDP_CHANGE, auteur=user, entite="User", entite_id=user.pk, requete=requete
        )
        emails.mot_de_passe_modifie(user.email)


# =========================================================================== profil


CHAMPS_UTILISATEUR_MODIFIABLES = ("prenom", "nom", "telephone")
CHAMPS_PROFIL_CLIENT_MODIFIABLES = ("type_client", "adresse_defaut", "latitude", "longitude")


def _verifier_telephone_libre(telephone: str | None, user: User) -> None:
    if telephone and User.objects.filter(telephone=telephone).exclude(pk=user.pk).exists():
        raise ValidationError({"telephone": ["Ce numéro est déjà utilisé."]})


def modifier_mon_profil(user: User, donnees: dict[str, Any], requete: Requete = None) -> User:
    profil_donnees: dict[str, Any] = donnees.pop("profil", None) or {}
    _verifier_telephone_libre(donnees.get("telephone"), user)
    champs = [c for c in CHAMPS_UTILISATEUR_MODIFIABLES if c in donnees]
    with transaction.atomic():
        for champ in champs:
            setattr(user, champ, donnees[champ])
        if champs:
            user.save(update_fields=champs)
        champs_profil: list[str] = []
        if user.role == Role.CLIENT and profil_donnees:
            profil = ClientProfile.objects.select_for_update().get(user=user)
            champs_profil = [c for c in CHAMPS_PROFIL_CLIENT_MODIFIABLES if c in profil_donnees]
            for champ in champs_profil:
                setattr(profil, champ, profil_donnees[champ])
            profil.save(update_fields=champs_profil)
        if champs or champs_profil:
            journaliser(
                ActionAudit.PROFIL_MODIFIE,
                auteur=user,
                entite="User",
                entite_id=user.pk,
                details={"champs": champs + champs_profil},
                requete=requete,
            )
    return user


# =========================================================================== gestion (ADMIN)

ROLES_CREABLES = frozenset({Role.LIVREUR, Role.GESTIONNAIRE, Role.ADMIN})


@dataclass(frozen=True)
class DonneesCompte:
    email: str
    prenom: str
    nom: str
    role: str
    telephone: str | None = None
    matricule: str | None = None


def creer_compte(auteur: User, donnees: DonneesCompte, requete: Requete = None) -> User:
    """Crée un compte livreur ou staff ; l'intéressé choisit son mot de passe par lien."""
    if donnees.role not in ROLES_CREABLES:
        raise ValidationError({"role": ["Rôle non autorisé."]})
    email = donnees.email.strip().lower()
    erreurs: dict[str, list[str]] = {}
    if User.objects.filter(email=email).exists():
        erreurs["email"] = ["Cette adresse est déjà utilisée."]
    if donnees.telephone and User.objects.filter(telephone=donnees.telephone).exists():
        erreurs["telephone"] = ["Ce numéro est déjà utilisé."]
    if donnees.role == Role.LIVREUR:
        if not donnees.matricule:
            erreurs["matricule"] = ["Le matricule est obligatoire pour un livreur."]
        elif LivreurProfile.objects.filter(matricule=donnees.matricule).exists():
            erreurs["matricule"] = ["Ce matricule est déjà utilisé."]
    if erreurs:
        raise ValidationError(erreurs)
    with transaction.atomic():
        user = User.objects.create_user(
            email,
            None,
            prenom=donnees.prenom,
            nom=donnees.nom,
            telephone=donnees.telephone,
            role=donnees.role,
        )
        if donnees.role == Role.LIVREUR:
            profil = LivreurProfile.objects.create(user=user, matricule=str(donnees.matricule))
            emplacement_de(profil)
        else:
            StaffProfile.objects.create(user=user)
        jeton = _creer_jeton(user, ObjetJeton.ACTIVATION)
        journaliser(
            ActionAudit.COMPTE_CREE,
            auteur=auteur,
            entite="User",
            entite_id=user.pk,
            details={"role": donnees.role},
            requete=requete,
        )
        emails.lien_activation(user.email, jeton)
    return user


def renvoyer_activation(auteur: User, cible: User, requete: Requete = None) -> None:
    if cible.has_usable_password() or not cible.is_active:
        raise OperationInterdite("Ce compte est déjà activé ou désactivé.")
    with transaction.atomic():
        jeton = _creer_jeton(cible, ObjetJeton.ACTIVATION)
        journaliser(
            ActionAudit.COMPTE_CREE,
            auteur=auteur,
            entite="User",
            entite_id=cible.pk,
            details={"renvoi_activation": True},
            requete=requete,
        )
        emails.lien_activation(cible.email, jeton)


def modifier_compte(
    auteur: User, cible: User, donnees: dict[str, Any], requete: Requete = None
) -> User:
    _verifier_telephone_libre(donnees.get("telephone"), cible)
    champs = [c for c in CHAMPS_UTILISATEUR_MODIFIABLES if c in donnees]
    if not champs:
        return cible
    with transaction.atomic():
        for champ in champs:
            setattr(cible, champ, donnees[champ])
        cible.save(update_fields=champs)
        journaliser(
            ActionAudit.PROFIL_MODIFIE,
            auteur=auteur,
            entite="User",
            entite_id=cible.pk,
            details={"champs": champs},
            requete=requete,
        )
    return cible


def _interdire_soi_meme(auteur: User, cible: User) -> None:
    if auteur.pk == cible.pk:
        raise OperationInterdite("Cette action ne peut pas s'appliquer à votre propre compte.")


def _proteger_dernier_admin(cible: User) -> None:
    if cible.role == Role.ADMIN and not (
        User.objects.select_for_update()
        .filter(role=Role.ADMIN, is_active=True)
        .exclude(pk=cible.pk)
        .exists()
    ):
        raise OperationInterdite("Impossible : il doit rester au moins un administrateur actif.")


def changer_role(auteur: User, cible: User, nouveau_role: str, requete: Requete = None) -> User:
    """Seulement entre GESTIONNAIRE et ADMIN (les profils client/livreur diffèrent)."""
    _interdire_soi_meme(auteur, cible)
    if cible.role not in ROLES_STAFF or nouveau_role not in ROLES_STAFF:
        raise OperationInterdite("Le rôle ne peut changer qu'entre gestionnaire et administrateur.")
    if cible.role == nouveau_role:
        return cible
    ancien = cible.role
    with transaction.atomic():
        if ancien == Role.ADMIN:
            _proteger_dernier_admin(cible)
        cible.role = nouveau_role
        cible.save(update_fields=["role"])
        revoquer_tous_les_jetons(cible)
        journaliser(
            ActionAudit.ROLE_CHANGE,
            auteur=auteur,
            entite="User",
            entite_id=cible.pk,
            details={"ancien": ancien, "nouveau": nouveau_role},
            requete=requete,
        )
    return cible


def _reevaluer_alertes_du_livreur(cible: User) -> None:
    """Un livreur désactivé n'est plus réapprovisionné : ses alertes de stock sont closes."""
    if cible.role == Role.LIVREUR:
        reevaluer_alertes(livreur=cible.profil_livreur)


def desactiver_compte(auteur: User, cible: User, requete: Requete = None) -> User:
    _interdire_soi_meme(auteur, cible)
    if cible.role == Role.SYSTEME:
        raise OperationInterdite("Le compte système ne se modifie pas.")
    with transaction.atomic():
        _proteger_dernier_admin(cible)
        cible.is_active = False
        cible.save(update_fields=["is_active"])
        revoquer_tous_les_jetons(cible)
        _reevaluer_alertes_du_livreur(cible)
        journaliser(
            ActionAudit.COMPTE_DESACTIVE,
            auteur=auteur,
            entite="User",
            entite_id=cible.pk,
            requete=requete,
        )
    return cible


def reactiver_compte(auteur: User, cible: User, requete: Requete = None) -> User:
    if cible.role == Role.SYSTEME:
        raise OperationInterdite("Le compte système ne se modifie pas.")
    with transaction.atomic():
        cible.is_active = True
        cible.save(update_fields=["is_active"])
        _reevaluer_alertes_du_livreur(cible)
        journaliser(
            ActionAudit.COMPTE_REACTIVE,
            auteur=auteur,
            entite="User",
            entite_id=cible.pk,
            requete=requete,
        )
    return cible


def deverrouiller_compte(auteur: User, cible: User, requete: Requete = None) -> User:
    with transaction.atomic():
        cible.echecs_connexion = 0
        cible.verrouille_jusqua = None
        cible.save(update_fields=["echecs_connexion", "verrouille_jusqua"])
        journaliser(
            ActionAudit.COMPTE_DEVERROUILLE,
            auteur=auteur,
            entite="User",
            entite_id=cible.pk,
            requete=requete,
        )
    return cible


def reinitialiser_2fa(auteur: User, cible: User, requete: Requete = None) -> User:
    """Appareil perdu : la 2FA sera réactivée au prochain login (obligatoire pour le staff)."""
    _interdire_soi_meme(auteur, cible)
    with transaction.atomic():
        _supprimer_2fa(cible)
        revoquer_tous_les_jetons(cible)
        journaliser(
            ActionAudit.DEUX_FACTEURS_REINITIALISE,
            auteur=auteur,
            entite="User",
            entite_id=cible.pk,
            requete=requete,
        )
    return cible
