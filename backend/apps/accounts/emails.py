"""E-mails du cycle de vie des comptes (texte brut, envoi différé après commit)."""

from __future__ import annotations

from django.conf import settings
from django.db import transaction

from apps.core.tasks import envoyer_email

_SIGNATURE = "\n\n— L'équipe ESSIVIVI\nCet e-mail est automatique, merci de ne pas y répondre."


def _planifier(destinataire: str, sujet: str, corps: str) -> None:
    """Envoi après validation de la transaction ; arguments masqués dans les logs Celery."""
    transaction.on_commit(
        lambda: envoyer_email.apply_async(
            args=(destinataire, sujet, corps + _SIGNATURE),
            argsrepr="(masqué)",
        )
    )


def _lien(chemin: str, jeton: str) -> str:
    # Jeton dans le fragment (#) : jamais envoyé au serveur ni dans le Referer.
    return f"{settings.FRONTEND_URL.rstrip('/')}/{chemin}#jeton={jeton}"


def code_verification(destinataire: str, code: str) -> None:
    _planifier(
        destinataire,
        "Votre code de vérification ESSIVIVI",
        f"Votre code de vérification est : {code}\n\n"
        "Il expire dans 10 minutes. Si vous n'avez pas créé de compte, ignorez ce message.",
    )


def tentative_inscription_existante(destinataire: str) -> None:
    _planifier(
        destinataire,
        "Tentative d'inscription ESSIVIVI",
        "Une inscription a été tentée avec votre adresse, qui possède déjà un compte.\n"
        "Si c'est vous, connectez-vous ou utilisez « mot de passe oublié ».\n"
        "Sinon, vous pouvez ignorer ce message.",
    )


def inscription_impossible(destinataire: str) -> None:
    _planifier(
        destinataire,
        "Inscription ESSIVIVI",
        "Votre inscription n'a pas pu aboutir : le numéro de téléphone indiqué est déjà "
        "associé à un compte. Contactez le service client si vous pensez qu'il s'agit "
        "d'une erreur.",
    )


def lien_reinitialisation(destinataire: str, jeton: str) -> None:
    _planifier(
        destinataire,
        "Réinitialisation de votre mot de passe ESSIVIVI",
        "Pour choisir un nouveau mot de passe, ouvrez ce lien (valable 30 minutes, "
        f"une seule fois) :\n{_lien('reinitialiser-mot-de-passe', jeton)}\n\n"
        "Si vous n'êtes pas à l'origine de cette demande, ignorez ce message : "
        "votre mot de passe reste inchangé.",
    )


def lien_activation(destinataire: str, jeton: str) -> None:
    _planifier(
        destinataire,
        "Activation de votre compte ESSIVIVI",
        "Un compte ESSIVIVI a été créé pour vous. Pour choisir votre mot de passe, "
        f"ouvrez ce lien (valable 72 heures, une seule fois) :\n"
        f"{_lien('activer-compte', jeton)}",
    )


def mot_de_passe_modifie(destinataire: str) -> None:
    _planifier(
        destinataire,
        "Votre mot de passe ESSIVIVI a été modifié",
        "Le mot de passe de votre compte vient d'être modifié et toutes vos sessions "
        "ont été fermées.\nSi vous n'êtes pas à l'origine de ce changement, utilisez "
        "immédiatement « mot de passe oublié » et contactez le service client.",
    )


def compte_verrouille(destinataire: str) -> None:
    _planifier(
        destinataire,
        "Connexions suspectes sur votre compte ESSIVIVI",
        "Plusieurs tentatives de connexion ont échoué sur votre compte, qui est "
        "temporairement verrouillé.\nSi ce n'était pas vous, nous vous conseillons de "
        "changer votre mot de passe.",
    )
