"""Vues des comptes : validation, appel du service, sérialisation. Rien d'autre."""

from __future__ import annotations

from typing import Any, cast

from django.db.models import Q, QuerySet
from django.shortcuts import get_object_or_404
from drf_spectacular.utils import OpenApiResponse, extend_schema
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.serializers import BaseSerializer
from rest_framework.views import APIView

from apps.accounts import services
from apps.accounts.api import serializers as s
from apps.accounts.jetons import rafraichir_jetons
from apps.accounts.models import ObjetJeton, Role, User
from apps.accounts.permissions import EstAdmin
from apps.accounts.throttling import THROTTLES_AUTH
from apps.core.securite import DureeMinimaleMixin

_MSG_INSCRIPTION = (
    "Si les informations sont valides, un code de vérification a été envoyé à l'adresse indiquée."
)
_MSG_RENVOI = "Si un compte en attente de vérification existe, un nouveau code a été envoyé."
_MSG_REINIT = "Si un compte existe pour cette adresse, un lien de réinitialisation a été envoyé."
_TAG_AUTH = ["auth"]
_TAG_MOI = ["me"]


def _valider(classe: type[BaseSerializer[Any]], request: Request) -> dict[str, Any]:
    serializer = classe(data=request.data)
    serializer.is_valid(raise_exception=True)
    return cast("dict[str, Any]", serializer.validated_data)


def _moi(request: Request) -> User:
    return cast("User", request.user)


def _reponse_connexion(resultat: services.ResultatConnexion) -> Response:
    corps: dict[str, Any] = {"statut": resultat.statut}
    if resultat.jetons:
        corps.update(resultat.jetons)
    if resultat.jeton_challenge:
        corps["jeton_challenge"] = resultat.jeton_challenge
    if resultat.codes_secours:
        corps["codes_secours"] = resultat.codes_secours
    return Response(corps)


class _VueAuthAnonyme(DureeMinimaleMixin, APIView):
    """Route anonyme sensible : throttling IP + compte, durée de réponse minimale."""

    authentication_classes = ()
    permission_classes = (AllowAny,)
    throttle_classes = THROTTLES_AUTH


# =========================================================================== auth/


class InscriptionView(_VueAuthAnonyme):
    @extend_schema(
        request=s.InscriptionSerializer, responses={202: s.MessageSerializer}, tags=_TAG_AUTH
    )
    def post(self, request: Request) -> Response:
        d = _valider(s.InscriptionSerializer, request)
        profil = {
            k: d[k] for k in ("type_client", "adresse_defaut", "latitude", "longitude") if k in d
        }
        services.inscrire_client(
            services.DonneesInscription(
                email=d["email"],
                mot_de_passe=d["mot_de_passe"],
                prenom=d["prenom"],
                nom=d["nom"],
                telephone=d.get("telephone"),
                profil=profil,
            ),
            request,
        )
        return Response({"detail": _MSG_INSCRIPTION}, status=status.HTTP_202_ACCEPTED)


class VerificationEmailView(_VueAuthAnonyme):
    @extend_schema(
        request=s.VerificationEmailSerializer, responses={200: s.MessageSerializer}, tags=_TAG_AUTH
    )
    def post(self, request: Request) -> Response:
        d = _valider(s.VerificationEmailSerializer, request)
        services.verifier_email(d["email"], d["code"], request)
        return Response({"detail": "Adresse e-mail vérifiée."})


class RenvoiCodeView(_VueAuthAnonyme):
    @extend_schema(request=s.EmailSerializer, responses={202: s.MessageSerializer}, tags=_TAG_AUTH)
    def post(self, request: Request) -> Response:
        d = _valider(s.EmailSerializer, request)
        services.renvoyer_code_verification(d["email"])
        return Response({"detail": _MSG_RENVOI}, status=status.HTTP_202_ACCEPTED)


class ConnexionView(_VueAuthAnonyme):
    @extend_schema(
        request=s.ConnexionSerializer,
        responses={200: s.ResultatConnexionSerializer},
        tags=_TAG_AUTH,
    )
    def post(self, request: Request) -> Response:
        d = _valider(s.ConnexionSerializer, request)
        return _reponse_connexion(services.connecter(d["identifiant"], d["mot_de_passe"], request))


class SecondFacteurView(_VueAuthAnonyme):
    @extend_schema(
        request=s.ChallengeCodeSerializer,
        responses={200: s.ResultatConnexionSerializer},
        tags=_TAG_AUTH,
    )
    def post(self, request: Request) -> Response:
        d = _valider(s.ChallengeCodeSerializer, request)
        return _reponse_connexion(
            services.verifier_second_facteur(d["jeton_challenge"], d["code"], request)
        )


class ActivationDeuxFacteursView(_VueAuthAnonyme):
    """Premier login staff, étape 1 : secret TOTP à scanner."""

    @extend_schema(
        request=s.ChallengeSerializer,
        responses={200: s.ConfigurationTOTPSerializer},
        tags=_TAG_AUTH,
    )
    def post(self, request: Request) -> Response:
        d = _valider(s.ChallengeSerializer, request)
        return Response(services.demarrer_activation_2fa(d["jeton_challenge"]))


class ConfirmationDeuxFacteursView(_VueAuthAnonyme):
    """Premier login staff, étape 2 : confirmation, codes de secours, jetons."""

    @extend_schema(
        request=s.ChallengeCodeTOTPSerializer,
        responses={200: s.ResultatConnexionSerializer},
        tags=_TAG_AUTH,
    )
    def post(self, request: Request) -> Response:
        d = _valider(s.ChallengeCodeTOTPSerializer, request)
        return _reponse_connexion(
            services.confirmer_activation_2fa(d["jeton_challenge"], d["code"], request)
        )


class RafraichissementView(APIView):
    authentication_classes = ()
    permission_classes = (AllowAny,)
    throttle_classes = THROTTLES_AUTH[:1]

    @extend_schema(
        request=s.RafraichissementSerializer, responses={200: s.JetonsSerializer}, tags=_TAG_AUTH
    )
    def post(self, request: Request) -> Response:
        d = _valider(s.RafraichissementSerializer, request)
        return Response(rafraichir_jetons(d["refresh"]))


class DeconnexionView(APIView):
    permission_classes = (IsAuthenticated,)

    @extend_schema(request=None, responses={204: None}, tags=_TAG_AUTH)
    def post(self, request: Request) -> Response:
        services.deconnecter(_moi(request), request)
        return Response(status=status.HTTP_204_NO_CONTENT)


class DemandeReinitialisationView(_VueAuthAnonyme):
    @extend_schema(
        request=s.DemandeReinitialisationSerializer,
        responses={202: s.MessageSerializer},
        tags=_TAG_AUTH,
    )
    def post(self, request: Request) -> Response:
        d = _valider(s.DemandeReinitialisationSerializer, request)
        services.demander_reinitialisation(d["email"], request)
        return Response({"detail": _MSG_REINIT}, status=status.HTTP_202_ACCEPTED)


class ConfirmationReinitialisationView(_VueAuthAnonyme):
    objet = ObjetJeton.REINITIALISATION

    @extend_schema(
        request=s.JetonMotDePasseSerializer, responses={200: s.MessageSerializer}, tags=_TAG_AUTH
    )
    def post(self, request: Request) -> Response:
        d = _valider(s.JetonMotDePasseSerializer, request)
        services.utiliser_jeton(d["jeton"], self.objet, d["mot_de_passe"], request)
        return Response({"detail": "Mot de passe enregistré. Vous pouvez vous connecter."})


class ActivationCompteView(ConfirmationReinitialisationView):
    objet = ObjetJeton.ACTIVATION


# =========================================================================== me/


class MoiView(APIView):
    permission_classes = (IsAuthenticated,)

    @extend_schema(responses={200: s.MoiSerializer}, tags=_TAG_MOI)
    def get(self, request: Request) -> Response:
        return Response(s.MoiSerializer(_moi(request)).data)

    @extend_schema(request=s.MoiSerializer, responses={200: s.MoiSerializer}, tags=_TAG_MOI)
    def patch(self, request: Request) -> Response:
        user = _moi(request)
        serializer = s.MoiSerializer(user, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        donnees = dict(serializer.validated_data)
        if "profil_client" in donnees:
            donnees["profil"] = donnees.pop("profil_client")
        services.modifier_mon_profil(user, donnees, request)
        user.refresh_from_db()
        return Response(s.MoiSerializer(user).data)


class ChangementMotDePasseView(APIView):
    permission_classes = (IsAuthenticated,)

    @extend_schema(request=s.ChangementMotDePasseSerializer, responses={204: None}, tags=_TAG_MOI)
    def post(self, request: Request) -> Response:
        d = _valider(s.ChangementMotDePasseSerializer, request)
        services.changer_mot_de_passe(
            _moi(request), d["mot_de_passe_actuel"], d["nouveau_mot_de_passe"], request
        )
        return Response(status=status.HTTP_204_NO_CONTENT)


class MoiDeuxFacteursActivationView(APIView):
    permission_classes = (IsAuthenticated,)

    @extend_schema(request=None, responses={200: s.ConfigurationTOTPSerializer}, tags=_TAG_MOI)
    def post(self, request: Request) -> Response:
        return Response(services.demarrer_2fa(_moi(request)))


class MoiDeuxFacteursConfirmationView(APIView):
    permission_classes = (IsAuthenticated,)

    @extend_schema(
        request=s.CodeTOTPSerializer, responses={200: s.CodesSecoursSerializer}, tags=_TAG_MOI
    )
    def post(self, request: Request) -> Response:
        d = _valider(s.CodeTOTPSerializer, request)
        return Response(
            {"codes_secours": services.confirmer_2fa(_moi(request), d["code"], request)}
        )


class MoiDeuxFacteursDesactivationView(APIView):
    permission_classes = (IsAuthenticated,)

    @extend_schema(request=s.Desactivation2FASerializer, responses={204: None}, tags=_TAG_MOI)
    def post(self, request: Request) -> Response:
        d = _valider(s.Desactivation2FASerializer, request)
        services.desactiver_2fa(_moi(request), d["mot_de_passe"], d["code"], request)
        return Response(status=status.HTTP_204_NO_CONTENT)


class MoiCodesSecoursView(APIView):
    permission_classes = (IsAuthenticated,)

    @extend_schema(
        request=s.CodeTOTPSerializer, responses={200: s.CodesSecoursSerializer}, tags=_TAG_MOI
    )
    def post(self, request: Request) -> Response:
        d = _valider(s.CodeTOTPSerializer, request)
        return Response(
            {"codes_secours": services.regenerer_codes_secours(_moi(request), d["code"], request)}
        )


# =========================================================================== users/ (ADMIN)


@extend_schema(tags=["users"])
class UtilisateurViewSet(
    mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet[User]
):
    permission_classes = (EstAdmin,)
    serializer_class = s.UtilisateurSerializer
    filterset_fields = ("role", "is_active")

    def get_queryset(self) -> QuerySet[User]:
        qs = (
            User.objects.exclude(role=Role.SYSTEME)
            .select_related("profil_livreur")
            .order_by("nom", "prenom")
        )
        recherche = self.request.query_params.get("recherche", "").strip()
        if recherche:
            qs = qs.filter(
                Q(email__icontains=recherche)
                | Q(nom__icontains=recherche)
                | Q(prenom__icontains=recherche)
                | Q(telephone__icontains=recherche)
            )
        return qs

    def _cible(self) -> User:
        return get_object_or_404(self.get_queryset(), pk=self.kwargs["pk"])

    def _repondre(self, user: User, code: int = status.HTTP_200_OK) -> Response:
        return Response(s.UtilisateurSerializer(user).data, status=code)

    @extend_schema(request=s.CreationCompteSerializer, responses={201: s.UtilisateurSerializer})
    def create(self, request: Request) -> Response:
        d = _valider(s.CreationCompteSerializer, request)
        user = services.creer_compte(
            _moi(request),
            services.DonneesCompte(
                email=d["email"],
                prenom=d["prenom"],
                nom=d["nom"],
                role=d["role"],
                telephone=d.get("telephone"),
                matricule=d.get("matricule") or None,
            ),
            request,
        )
        return self._repondre(user, status.HTTP_201_CREATED)

    @extend_schema(request=s.ModificationCompteSerializer, responses={200: s.UtilisateurSerializer})
    def partial_update(self, request: Request, pk: str | None = None) -> Response:
        d = _valider(s.ModificationCompteSerializer, request)
        return self._repondre(services.modifier_compte(_moi(request), self._cible(), d, request))

    @extend_schema(request=s.ChangementRoleSerializer, responses={200: s.UtilisateurSerializer})
    @action(detail=True, methods=["post"], url_path="role")
    def role(self, request: Request, pk: str | None = None) -> Response:
        d = _valider(s.ChangementRoleSerializer, request)
        return self._repondre(
            services.changer_role(_moi(request), self._cible(), d["role"], request)
        )

    @extend_schema(request=None, responses={200: s.UtilisateurSerializer})
    @action(detail=True, methods=["post"])
    def deactivate(self, request: Request, pk: str | None = None) -> Response:
        return self._repondre(services.desactiver_compte(_moi(request), self._cible(), request))

    @extend_schema(request=None, responses={200: s.UtilisateurSerializer})
    @action(detail=True, methods=["post"])
    def reactivate(self, request: Request, pk: str | None = None) -> Response:
        return self._repondre(services.reactiver_compte(_moi(request), self._cible(), request))

    @extend_schema(request=None, responses={200: s.UtilisateurSerializer})
    @action(detail=True, methods=["post"])
    def unlock(self, request: Request, pk: str | None = None) -> Response:
        return self._repondre(services.deverrouiller_compte(_moi(request), self._cible(), request))

    @extend_schema(request=None, responses={200: s.UtilisateurSerializer})
    @action(detail=True, methods=["post"], url_path="reset-2fa")
    def reset_2fa(self, request: Request, pk: str | None = None) -> Response:
        return self._repondre(services.reinitialiser_2fa(_moi(request), self._cible(), request))

    @extend_schema(request=None, responses={202: OpenApiResponse(description="Lien renvoyé")})
    @action(detail=True, methods=["post"], url_path="resend-activation")
    def resend_activation(self, request: Request, pk: str | None = None) -> Response:
        services.renvoyer_activation(_moi(request), self._cible(), request)
        return Response(status=status.HTTP_202_ACCEPTED)
