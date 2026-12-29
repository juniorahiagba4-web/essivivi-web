"""Fabriques de comptes pour les tests (tous les rôles)."""

from __future__ import annotations

from typing import Any, cast

import factory
from django_otp.oath import totp
from django_otp.plugins.otp_totp.models import TOTPDevice

from apps.accounts.models import (
    ClientProfile,
    LivreurProfile,
    Role,
    StaffProfile,
    User,
)

MOT_DE_PASSE = "Bissap-Lome-2026!"


class _UserFactory(factory.django.DjangoModelFactory[User]):
    class Meta:
        model = User
        skip_postgeneration_save = True

    email = factory.Sequence(lambda n: f"utilisateur{n}@exemple.tg")
    prenom = factory.Faker("first_name", locale="fr_FR")
    nom = factory.Faker("last_name", locale="fr_FR")
    role = Role.CLIENT
    email_verifie = True

    @factory.post_generation
    def mot_de_passe(self, create: bool, valeur: str | None, **kwargs: Any) -> None:
        user = cast("User", self)  # post_generation reçoit l'instance créée
        user.set_password(valeur or MOT_DE_PASSE)
        if create:
            user.save(update_fields=["password"])


class _ClientFactory(_UserFactory):
    role = Role.CLIENT
    profil = factory.RelatedFactory(
        "apps.accounts.tests.factories._ClientProfileFactory", factory_related_name="user"
    )


class _ClientProfileFactory(factory.django.DjangoModelFactory[ClientProfile]):
    class Meta:
        model = ClientProfile


class _LivreurFactory(_UserFactory):
    role = Role.LIVREUR
    profil = factory.RelatedFactory(
        "apps.accounts.tests.factories._LivreurProfileFactory", factory_related_name="user"
    )


class _LivreurProfileFactory(factory.django.DjangoModelFactory[LivreurProfile]):
    class Meta:
        model = LivreurProfile

    matricule = factory.Sequence(lambda n: f"LIV-{n:04d}")


class _GestionnaireFactory(_UserFactory):
    role = Role.GESTIONNAIRE
    profil = factory.RelatedFactory(
        "apps.accounts.tests.factories._StaffProfileFactory", factory_related_name="user"
    )


class _AdminFactory(_GestionnaireFactory):
    role = Role.ADMIN


class _StaffProfileFactory(factory.django.DjangoModelFactory[StaffProfile]):
    class Meta:
        model = StaffProfile


# --------------------------------------------------------------------------- API typée
# factory_boy ne type pas l'appel d'une fabrique : ces fonctions renvoient un ``User``.


def UserFactory(**kwargs: Any) -> User:  # noqa: N802
    return cast("User", _UserFactory(**kwargs))


def ClientFactory(**kwargs: Any) -> User:  # noqa: N802
    return cast("User", _ClientFactory(**kwargs))


def LivreurFactory(**kwargs: Any) -> User:  # noqa: N802
    return cast("User", _LivreurFactory(**kwargs))


def GestionnaireFactory(**kwargs: Any) -> User:  # noqa: N802
    return cast("User", _GestionnaireFactory(**kwargs))


def AdminFactory(**kwargs: Any) -> User:  # noqa: N802
    return cast("User", _AdminFactory(**kwargs))


def activer_totp(user: User) -> TOTPDevice:
    """Appareil TOTP confirmé (2FA active)."""
    appareil: TOTPDevice = TOTPDevice.objects.create(user=user, name="test", confirmed=True)
    return appareil


def code_totp(appareil: TOTPDevice) -> str:
    """Code TOTP valide à l'instant courant pour ``appareil``."""
    appareil.refresh_from_db()
    valeur = totp(appareil.bin_key, appareil.step, appareil.t0, appareil.digits, appareil.drift)
    return f"{valeur:0{appareil.digits}d}"
