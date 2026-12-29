"""Utilisateurs, profils par rôle et secrets à usage unique.

Aucun secret n'est stocké en clair : mots de passe (Argon2), codes et jetons
(HMAC-SHA256, voir :mod:`apps.accounts.hachage`).
"""

from __future__ import annotations

import uuid
from typing import Any, ClassVar

from django.contrib.auth.base_user import AbstractBaseUser, BaseUserManager
from django.db import models
from django.db.models.functions import Lower
from django.utils import timezone

REGEX_TELEPHONE = r"^\+[1-9][0-9]{7,14}$"  # E.164


class Role(models.TextChoices):
    CLIENT = "CLIENT", "Client"
    LIVREUR = "LIVREUR", "Livreur"
    GESTIONNAIRE = "GESTIONNAIRE", "Gestionnaire"
    ADMIN = "ADMIN", "Administrateur"
    SYSTEME = "SYSTEME", "Système"  # auteur des actions automatiques (Q8), sans connexion


ROLES_STAFF: frozenset[str] = frozenset({Role.GESTIONNAIRE, Role.ADMIN})
# Choix exposés par l'API (nommés dans SPECTACULAR_SETTINGS["ENUM_NAME_OVERRIDES"]).
CHOIX_ROLES_CREABLES = [(r.value, r.label) for r in (Role.LIVREUR, Role.GESTIONNAIRE, Role.ADMIN)]
CHOIX_ROLES_STAFF = [(r.value, r.label) for r in (Role.GESTIONNAIRE, Role.ADMIN)]


class UserManager(BaseUserManager["User"]):
    use_in_migrations = True

    def _creer(self, email: str, password: str | None, **champs: Any) -> User:
        if not email:
            raise ValueError("L'adresse e-mail est obligatoire.")
        user = self.model(email=email.strip().lower(), **champs)
        if password:
            user.set_password(password)
        else:
            user.set_unusable_password()
        user.full_clean(exclude=["password"])
        user.save(using=self._db)
        return user

    def create_user(self, email: str, password: str | None = None, **champs: Any) -> User:
        champs.setdefault("role", Role.CLIENT)
        return self._creer(email, password, **champs)

    def create_superuser(self, email: str, password: str | None = None, **champs: Any) -> User:
        """Premier administrateur (``createsuperuser``). La 2FA s'active au premier login."""
        champs.update(role=Role.ADMIN, email_verifie=True, is_active=True)
        user = self._creer(email, password, **champs)
        StaffProfile.objects.get_or_create(user=user)
        return user


class User(AbstractBaseUser):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    email = models.EmailField("adresse e-mail", max_length=254, unique=True)
    telephone = models.CharField(max_length=16, unique=True, null=True, blank=True)
    prenom = models.CharField(max_length=100)
    nom = models.CharField(max_length=100)
    role = models.CharField(max_length=16, choices=Role.choices, default=Role.CLIENT)
    is_active = models.BooleanField("actif", default=True)
    email_verifie = models.BooleanField(default=False)
    date_creation = models.DateTimeField(default=timezone.now)
    # Incrémentée à chaque révocation globale : invalide tous les jetons émis.
    version_jetons = models.PositiveIntegerField(default=0)
    # Verrouillage progressif après échecs de connexion.
    echecs_connexion = models.PositiveSmallIntegerField(default=0)
    verrouille_jusqua = models.DateTimeField(null=True, blank=True)

    objects: ClassVar[UserManager] = UserManager()

    USERNAME_FIELD = "email"
    EMAIL_FIELD = "email"
    REQUIRED_FIELDS: ClassVar[list[str]] = ["prenom", "nom"]

    class Meta:
        verbose_name = "utilisateur"
        constraints = (
            models.CheckConstraint(
                condition=models.Q(email=Lower("email")), name="user_email_minuscules"
            ),
            models.CheckConstraint(
                condition=models.Q(telephone__isnull=True)
                | models.Q(telephone__regex=REGEX_TELEPHONE),
                name="user_telephone_e164",
            ),
            models.CheckConstraint(
                condition=models.Q(role__in=Role.values), name="user_role_valide"
            ),
        )

    def __str__(self) -> str:
        return f"{self.prenom} {self.nom}".strip() or str(self.id)

    # --- Rôles -------------------------------------------------------------
    @property
    def est_staff(self) -> bool:
        return self.role in ROLES_STAFF

    @property
    def est_admin(self) -> bool:
        return self.role == Role.ADMIN

    # --- Compatibilité admin Django (réservé au rôle ADMIN) ------------------
    @property
    def is_staff(self) -> bool:
        return self.is_active and self.est_admin

    @property
    def is_superuser(self) -> bool:
        return self.is_staff

    def has_perm(self, perm: str, obj: object | None = None) -> bool:
        return self.is_staff

    def has_perms(self, perm_list: Any, obj: object | None = None) -> bool:
        return self.is_staff

    def has_module_perms(self, app_label: str) -> bool:
        return self.is_staff

    def get_full_name(self) -> str:
        return str(self)

    def get_short_name(self) -> str:
        return self.prenom

    def est_verrouille(self, maintenant: Any = None) -> bool:
        maintenant = maintenant or timezone.now()
        return self.verrouille_jusqua is not None and self.verrouille_jusqua > maintenant


class TypeClient(models.TextChoices):
    PARTICULIER = "PARTICULIER", "Particulier"
    BAR = "BAR", "Bar"
    RESTAURANT = "RESTAURANT", "Restaurant"
    BOUTIQUE = "BOUTIQUE", "Boutique"


def _contraintes_coordonnees(
    prefixe: str, lat: str, lng: str
) -> tuple[models.CheckConstraint, ...]:
    return (
        models.CheckConstraint(
            condition=models.Q(**{f"{lat}__isnull": True})
            | models.Q(**{f"{lat}__gte": -90, f"{lat}__lte": 90}),
            name=f"{prefixe}_latitude_valide",
        ),
        models.CheckConstraint(
            condition=models.Q(**{f"{lng}__isnull": True})
            | models.Q(**{f"{lng}__gte": -180, f"{lng}__lte": 180}),
            name=f"{prefixe}_longitude_valide",
        ),
    )


class ClientProfile(models.Model):
    user = models.OneToOneField(User, on_delete=models.PROTECT, related_name="profil_client")
    type_client = models.CharField(
        max_length=16, choices=TypeClient.choices, default=TypeClient.PARTICULIER
    )
    adresse_defaut = models.CharField(max_length=255, blank=True)
    latitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    longitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    prepaiement_exige = models.BooleanField(default=False)

    class Meta:
        verbose_name = "profil client"
        constraints = _contraintes_coordonnees("client", "latitude", "longitude")

    def __str__(self) -> str:
        return f"Client {self.user}"


class StatutLivreur(models.TextChoices):
    DISPONIBLE = "DISPONIBLE", "Disponible"
    EN_LIVRAISON = "EN_LIVRAISON", "En livraison"
    HORS_SERVICE = "HORS_SERVICE", "Hors service"
    SUSPENDU = "SUSPENDU", "Suspendu"


class LivreurProfile(models.Model):
    user = models.OneToOneField(User, on_delete=models.PROTECT, related_name="profil_livreur")
    matricule = models.CharField(max_length=20, unique=True)
    statut = models.CharField(
        max_length=16, choices=StatutLivreur.choices, default=StatutLivreur.HORS_SERVICE
    )
    derniere_latitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    derniere_longitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    derniere_position_le = models.DateTimeField(null=True, blank=True)
    # Compteur de refus du jour (RG09, phase 4) et jour (Africa/Lome) auquel il se rapporte.
    refus_du_jour = models.PositiveSmallIntegerField(default=0)
    date_compteur_refus = models.DateField(null=True, blank=True)

    class Meta:
        verbose_name = "profil livreur"
        constraints = _contraintes_coordonnees("livreur", "derniere_latitude", "derniere_longitude")

    def __str__(self) -> str:
        return f"Livreur {self.matricule}"


class StaffProfile(models.Model):
    """Profil des rôles Web. Le rôle (GESTIONNAIRE | ADMIN) est porté par ``User.role``
    (source unique, voir ADR 0007) et exposé ici en lecture."""

    user = models.OneToOneField(User, on_delete=models.PROTECT, related_name="profil_staff")
    deux_facteurs_active_le = models.DateTimeField(null=True, blank=True)

    class Meta:
        verbose_name = "profil staff"

    def __str__(self) -> str:
        return f"Staff {self.user}"

    @property
    def role(self) -> str:
        return self.user.role


class CodeVerificationEmail(models.Model):
    """Code à 6 chiffres envoyé par e-mail (10 min, 5 essais)."""

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="+")
    code_hash = models.CharField(max_length=64)
    expire_le = models.DateTimeField()
    essais = models.PositiveSmallIntegerField(default=0)
    utilise_le = models.DateTimeField(null=True, blank=True)
    cree_le = models.DateTimeField(default=timezone.now)

    class Meta:
        verbose_name = "code de vérification d'e-mail"
        indexes = (models.Index(fields=("user", "-cree_le"), name="code_email_user_idx"),)

    def __str__(self) -> str:  # jamais le code, même haché
        return f"Code e-mail de {self.user_id} ({self.cree_le:%Y-%m-%d %H:%M})"


class ObjetJeton(models.TextChoices):
    REINITIALISATION = "REINITIALISATION", "Réinitialisation du mot de passe"
    ACTIVATION = "ACTIVATION", "Activation de compte"


class JetonUsageUnique(models.Model):
    """Jeton de lien e-mail (réinitialisation 30 min, activation 72 h)."""

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="+")
    objet = models.CharField(max_length=16, choices=ObjetJeton.choices)
    jeton_hash = models.CharField(max_length=64, unique=True)
    expire_le = models.DateTimeField()
    utilise_le = models.DateTimeField(null=True, blank=True)
    cree_le = models.DateTimeField(default=timezone.now)

    class Meta:
        verbose_name = "jeton à usage unique"

    def __str__(self) -> str:
        return f"{self.get_objet_display()} de {self.user_id} ({self.cree_le:%Y-%m-%d %H:%M})"


class CodeSecours(models.Model):
    """Code de secours 2FA (10 par génération, chacun à usage unique)."""

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="codes_secours")
    code_hash = models.CharField(max_length=64)
    utilise_le = models.DateTimeField(null=True, blank=True)
    cree_le = models.DateTimeField(default=timezone.now)

    class Meta:
        verbose_name = "code de secours"
        constraints = (
            models.UniqueConstraint(fields=("user", "code_hash"), name="code_secours_unique"),
        )

    def __str__(self) -> str:
        return f"Code de secours de {self.user_id}"
