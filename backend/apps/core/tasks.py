"""Tâches Celery transverses."""

from __future__ import annotations

from smtplib import SMTPException

from celery import shared_task
from django.conf import settings
from django.core.mail import send_mail


@shared_task(  # type: ignore[untyped-decorator]
    autoretry_for=(SMTPException, OSError),
    retry_backoff=True,
    retry_backoff_max=600,
    retry_jitter=True,
    max_retries=5,
)
def envoyer_email(destinataire: str, sujet: str, corps: str) -> None:
    """Envoie un e-mail texte (délai réseau borné par ``EMAIL_TIMEOUT``).

    Le corps peut contenir un code ou un lien à usage unique : l'appelant
    masque les arguments dans les journaux Celery (``argsrepr``).
    """
    send_mail(sujet, corps, settings.DEFAULT_FROM_EMAIL, [destinataire], fail_silently=False)
