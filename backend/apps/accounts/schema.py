"""Extensions drf-spectacular : décrit l'authentification JWT dans le schéma OpenAPI."""

from drf_spectacular.contrib.rest_framework_simplejwt import SimpleJWTScheme


class AuthentificationJWTScheme(SimpleJWTScheme):  # type: ignore[no-untyped-call]
    target_class = "apps.accounts.authentication.AuthentificationJWT"
    name = "jwtAuth"
