from django.apps import AppConfig


class AccountsConfig(AppConfig):
    name = "apps.accounts"
    label = "accounts"
    verbose_name = "Comptes"

    def ready(self) -> None:
        # Enregistre l'extension OpenAPI de l'authentification JWT.
        from apps.accounts import schema  # noqa: F401, PLC0415
