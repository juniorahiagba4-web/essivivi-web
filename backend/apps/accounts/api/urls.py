from django.urls import path
from rest_framework.routers import SimpleRouter

from apps.accounts.api import views as v

routeur = SimpleRouter(trailing_slash=True)
routeur.register("users", v.UtilisateurViewSet, basename="users")

urlpatterns = [
    # auth/
    path("auth/register/", v.InscriptionView.as_view(), name="auth-register"),
    path("auth/email/verify/", v.VerificationEmailView.as_view(), name="auth-email-verify"),
    path("auth/email/resend/", v.RenvoiCodeView.as_view(), name="auth-email-resend"),
    path("auth/login/", v.ConnexionView.as_view(), name="auth-login"),
    path("auth/login/2fa/", v.SecondFacteurView.as_view(), name="auth-login-2fa"),
    path("auth/2fa/setup/", v.ActivationDeuxFacteursView.as_view(), name="auth-2fa-setup"),
    path("auth/2fa/confirm/", v.ConfirmationDeuxFacteursView.as_view(), name="auth-2fa-confirm"),
    path("auth/token/refresh/", v.RafraichissementView.as_view(), name="auth-token-refresh"),
    path("auth/logout/", v.DeconnexionView.as_view(), name="auth-logout"),
    path(
        "auth/password/reset/", v.DemandeReinitialisationView.as_view(), name="auth-password-reset"
    ),
    path(
        "auth/password/reset/confirm/",
        v.ConfirmationReinitialisationView.as_view(),
        name="auth-password-reset-confirm",
    ),
    path("auth/activate/", v.ActivationCompteView.as_view(), name="auth-activate"),
    # me/
    path("me/", v.MoiView.as_view(), name="me"),
    path("me/password/", v.ChangementMotDePasseView.as_view(), name="me-password"),
    path("me/2fa/setup/", v.MoiDeuxFacteursActivationView.as_view(), name="me-2fa-setup"),
    path("me/2fa/confirm/", v.MoiDeuxFacteursConfirmationView.as_view(), name="me-2fa-confirm"),
    path("me/2fa/disable/", v.MoiDeuxFacteursDesactivationView.as_view(), name="me-2fa-disable"),
    path("me/2fa/backup-codes/", v.MoiCodesSecoursView.as_view(), name="me-2fa-backup-codes"),
    *routeur.urls,
]
