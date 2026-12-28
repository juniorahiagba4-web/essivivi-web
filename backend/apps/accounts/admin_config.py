"""Configuration de l'app d'admin Django (aucun import de modèle ici)."""

from django.contrib.admin.apps import AdminConfig


class AdminEssiviviConfig(AdminConfig):
    """Remplace le site d'admin par défaut par un site exigeant la 2FA."""

    default_site = "apps.accounts.admin_site.SiteAdminEssivivi"
