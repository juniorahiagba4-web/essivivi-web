"""Sérialiseurs des comptes : champs explicites, champs sensibles en lecture seule."""

from __future__ import annotations

from typing import Any

from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import serializers

from apps.accounts.models import (
    CHOIX_ROLES_CREABLES,
    CHOIX_ROLES_STAFF,
    ClientProfile,
    LivreurProfile,
    Role,
    TypeClient,
    User,
)
from apps.accounts.services import a_deux_facteurs
from apps.accounts.validators import normaliser_telephone

_CODE_6_CHIFFRES = r"^\d{6}$"


class ChampTelephone(serializers.CharField):
    """Accepte les formats usuels, normalise en E.164 (un numéro à 8 chiffres est togolais)."""

    def __init__(self, **kwargs: Any) -> None:
        kwargs.setdefault("max_length", 32)
        super().__init__(**kwargs)

    def to_internal_value(self, data: Any) -> Any:
        valeur = super().to_internal_value(data)
        if not valeur:
            return None
        try:
            return normaliser_telephone(valeur)
        except DjangoValidationError as exc:
            raise serializers.ValidationError(exc.messages) from exc


def _coordonnee(limite: int) -> serializers.DecimalField:
    return serializers.DecimalField(
        max_digits=9,
        decimal_places=6,
        min_value=-limite,
        max_value=limite,
        required=False,
        allow_null=True,
    )


# =========================================================================== authentification


class InscriptionSerializer(serializers.Serializer[Any]):
    email = serializers.EmailField(max_length=254)
    mot_de_passe = serializers.CharField(write_only=True, max_length=128, trim_whitespace=False)
    prenom = serializers.CharField(max_length=100)
    nom = serializers.CharField(max_length=100)
    telephone = ChampTelephone(required=False, allow_blank=True, allow_null=True)
    type_client = serializers.ChoiceField(
        choices=TypeClient.choices, default=TypeClient.PARTICULIER
    )
    adresse_defaut = serializers.CharField(max_length=255, required=False, allow_blank=True)
    latitude = _coordonnee(90)
    longitude = _coordonnee(180)

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        candidat = User(
            email=attrs["email"].lower(),
            prenom=attrs["prenom"],
            nom=attrs["nom"],
            telephone=attrs.get("telephone"),
        )
        try:
            validate_password(attrs["mot_de_passe"], candidat)
        except DjangoValidationError as exc:
            raise serializers.ValidationError({"mot_de_passe": list(exc.messages)}) from exc
        return attrs


class EmailSerializer(serializers.Serializer[Any]):
    email = serializers.EmailField(max_length=254)


class VerificationEmailSerializer(EmailSerializer):
    code = serializers.RegexField(_CODE_6_CHIFFRES, max_length=6)


class ConnexionSerializer(serializers.Serializer[Any]):
    identifiant = serializers.CharField(max_length=254, help_text="E-mail ou téléphone.")
    mot_de_passe = serializers.CharField(write_only=True, max_length=128, trim_whitespace=False)


class ChallengeSerializer(serializers.Serializer[Any]):
    jeton_challenge = serializers.CharField(max_length=512)


class ChallengeCodeSerializer(ChallengeSerializer):
    code = serializers.CharField(
        max_length=16, help_text="Code TOTP à 6 chiffres ou code de secours."
    )


class ChallengeCodeTOTPSerializer(ChallengeSerializer):
    code = serializers.RegexField(_CODE_6_CHIFFRES, max_length=6)


class JetonsSerializer(serializers.Serializer[Any]):
    access = serializers.CharField()
    refresh = serializers.CharField()


class ResultatConnexionSerializer(serializers.Serializer[Any]):
    statut = serializers.ChoiceField(
        choices=["CONNECTE", "DEUX_FACTEURS_REQUIS", "DEUX_FACTEURS_A_ACTIVER"]
    )
    access = serializers.CharField(required=False)
    refresh = serializers.CharField(required=False)
    jeton_challenge = serializers.CharField(required=False)
    codes_secours = serializers.ListField(child=serializers.CharField(), required=False)


class RafraichissementSerializer(serializers.Serializer[Any]):
    refresh = serializers.CharField(max_length=2048)


class ConfigurationTOTPSerializer(serializers.Serializer[Any]):
    secret = serializers.CharField(help_text="Clé base32 (saisie manuelle).")
    otpauth_uri = serializers.CharField(help_text="URI à afficher en QR code.")


class CodesSecoursSerializer(serializers.Serializer[Any]):
    codes_secours = serializers.ListField(child=serializers.CharField())


class CodeTOTPSerializer(serializers.Serializer[Any]):
    code = serializers.RegexField(_CODE_6_CHIFFRES, max_length=6)


class Desactivation2FASerializer(CodeTOTPSerializer):
    mot_de_passe = serializers.CharField(write_only=True, max_length=128, trim_whitespace=False)


class DemandeReinitialisationSerializer(EmailSerializer):
    pass


class JetonMotDePasseSerializer(serializers.Serializer[Any]):
    jeton = serializers.CharField(max_length=128)
    mot_de_passe = serializers.CharField(write_only=True, max_length=128, trim_whitespace=False)


class ChangementMotDePasseSerializer(serializers.Serializer[Any]):
    mot_de_passe_actuel = serializers.CharField(
        write_only=True, max_length=128, trim_whitespace=False
    )
    nouveau_mot_de_passe = serializers.CharField(
        write_only=True, max_length=128, trim_whitespace=False
    )


class MessageSerializer(serializers.Serializer[Any]):
    detail = serializers.CharField()


# =========================================================================== profil (me)


class ProfilClientSerializer(serializers.ModelSerializer[ClientProfile]):
    latitude = _coordonnee(90)
    longitude = _coordonnee(180)

    class Meta:
        model = ClientProfile
        fields = ("type_client", "adresse_defaut", "latitude", "longitude", "prepaiement_exige")
        read_only_fields = ("prepaiement_exige",)


class ProfilLivreurSerializer(serializers.ModelSerializer[LivreurProfile]):
    class Meta:
        model = LivreurProfile
        fields = ("matricule", "statut")
        read_only_fields = fields


class MoiSerializer(serializers.ModelSerializer[User]):
    telephone = ChampTelephone(required=False, allow_blank=True, allow_null=True)
    deux_facteurs_actif = serializers.SerializerMethodField()
    profil_client = ProfilClientSerializer(required=False)
    profil_livreur = ProfilLivreurSerializer(read_only=True)

    class Meta:
        model = User
        fields = (
            "id",
            "email",
            "telephone",
            "prenom",
            "nom",
            "role",
            "email_verifie",
            "deux_facteurs_actif",
            "profil_client",
            "profil_livreur",
        )
        read_only_fields = ("id", "email", "role", "email_verifie")

    def get_deux_facteurs_actif(self, obj: User) -> bool:
        return a_deux_facteurs(obj)

    def to_representation(self, instance: User) -> dict[str, Any]:
        donnees = super().to_representation(instance)
        if instance.role != Role.CLIENT:
            donnees.pop("profil_client", None)
        if instance.role != Role.LIVREUR:
            donnees.pop("profil_livreur", None)
        return donnees


# =========================================================================== gestion (ADMIN)


class UtilisateurSerializer(serializers.ModelSerializer[User]):
    """Lecture d'un compte par un administrateur."""

    deux_facteurs_actif = serializers.SerializerMethodField()
    verrouille = serializers.SerializerMethodField()
    active = serializers.SerializerMethodField(
        help_text="Mot de passe choisi (lien d'activation utilisé)."
    )
    matricule = serializers.CharField(
        source="profil_livreur.matricule", read_only=True, default=None
    )

    class Meta:
        model = User
        fields = (
            "id",
            "email",
            "telephone",
            "prenom",
            "nom",
            "role",
            "is_active",
            "email_verifie",
            "active",
            "verrouille",
            "deux_facteurs_actif",
            "matricule",
            "date_creation",
            "last_login",
        )
        read_only_fields = fields

    def get_deux_facteurs_actif(self, obj: User) -> bool:
        return a_deux_facteurs(obj)

    def get_verrouille(self, obj: User) -> bool:
        return obj.est_verrouille()

    def get_active(self, obj: User) -> bool:
        return obj.has_usable_password()


class CreationCompteSerializer(serializers.Serializer[Any]):
    email = serializers.EmailField(max_length=254)
    prenom = serializers.CharField(max_length=100)
    nom = serializers.CharField(max_length=100)
    telephone = ChampTelephone(required=False, allow_blank=True, allow_null=True)
    role = serializers.ChoiceField(choices=CHOIX_ROLES_CREABLES)
    matricule = serializers.CharField(max_length=20, required=False, allow_blank=True)


class ModificationCompteSerializer(serializers.Serializer[Any]):
    prenom = serializers.CharField(max_length=100, required=False)
    nom = serializers.CharField(max_length=100, required=False)
    telephone = ChampTelephone(required=False, allow_blank=True, allow_null=True)


class ChangementRoleSerializer(serializers.Serializer[Any]):
    role = serializers.ChoiceField(choices=CHOIX_ROLES_STAFF)
