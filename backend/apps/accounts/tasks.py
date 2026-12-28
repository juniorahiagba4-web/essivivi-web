"""Tâches planifiées des comptes."""

from __future__ import annotations

from datetime import timedelta

from celery import shared_task
from django.utils import timezone
from rest_framework_simplejwt.token_blacklist.models import OutstandingToken

from apps.accounts.models import CodeVerificationEmail, JetonUsageUnique
from apps.core.logging import get_logger

logger = get_logger(__name__)

# Conservés un jour après expiration (diagnostic), puis supprimés.
DELAI_CONSERVATION = timedelta(days=1)


@shared_task  # type: ignore[untyped-decorator]
def purger_secrets_expires() -> dict[str, int]:
    """Supprime codes, jetons de lien et jetons JWT expirés (minimisation des données)."""
    limite = timezone.now() - DELAI_CONSERVATION
    codes, _ = CodeVerificationEmail.objects.filter(expire_le__lt=limite).delete()
    liens, _ = JetonUsageUnique.objects.filter(expire_le__lt=limite).delete()
    # La suppression d'un OutstandingToken entraîne celle de son BlacklistedToken.
    jwt, _ = OutstandingToken.objects.filter(expires_at__lt=limite).delete()
    bilan = {"codes": codes, "liens": liens, "jwt": jwt}
    logger.info("secrets_expires_purges", **bilan)
    return bilan
