import uuid
from functools import lru_cache
from django.db.models import Q
from datetime import timedelta
from django.utils import timezone
from django.utils.translation import gettext_lazy as _
from django.db import models
from django.contrib.auth.models import Group
from django.contrib.auth.models import AbstractBaseUser, PermissionsMixin, BaseUserManager
from phonenumber_field.modelfields import PhoneNumberField
from base.models import BaseModel, OptimizedImageMixin
from django.contrib.auth.models import Permission
from django.core.exceptions import ValidationError
from base.models import BaseModel

from cafette import settings
from utils import days_before_expirartion


class PermissionProxy(Permission):
    default_url = "accounts:permission-list"
    detail_url = "accounts:permission-detail"
    update_url = "accounts:permission-update"
    create_url = None

    class Meta:
        proxy = True
        verbose_name = _("Permission")
        verbose_name_plural = _("Permissions")

    @classmethod
    def get_default_url(cls):
        return cls.default_url

    @classmethod
    def get_detail_url(cls):
        return cls.detail_url

    @classmethod
    def get_update_url(cls):
        return cls.update_url

    @classmethod
    def get_create_url(cls):
        return cls.create_url


class CustomUserManager(BaseUserManager):

    def _create_user(self, email=None, password=None, **extra_fields):
        """
        Create and save a user with optional email, phone or unique identifier.
        """

        if email:
            email = self.normalize_email(email)

        user = self.model(email=email, **extra_fields)

        if password:
            user.set_password(password)
        else:
            user.set_unusable_password()

        user.full_clean()
        user.save(using=self._db)

        return user

    def create_user(self, email=None, password=None, **extra_fields):
        extra_fields.setdefault("is_active", True)
        extra_fields.setdefault("is_staff", False)
        extra_fields.setdefault("is_superuser", False)

        return self._create_user(email=email, password=password, **extra_fields)

    def create_superuser(self, email=None, password=None, **extra_fields):

        if not email:
            raise ValueError(_("Superusers must have an email address."))

        extra_fields.setdefault("is_staff", True)
        extra_fields.setdefault("is_superuser", True)
        extra_fields.setdefault("is_platform_admin", True)

        if extra_fields.get("is_staff") is not True:
            raise ValueError(_("Superuser must have is_staff=True."))

        if extra_fields.get("is_superuser") is not True:
            raise ValueError(_("Superuser must have is_superuser=True."))

        if extra_fields.get("is_platform_admin") is not True:
            raise ValueError(_("Superuser must have is_platform_admin=True."))

        return self._create_user(email=email, password=password, **extra_fields)


class CustomUser(AbstractBaseUser, PermissionsMixin, BaseModel):

    email = models.EmailField(
        unique=True,
        null=True,
        blank=True,
        verbose_name=_("Email"),
    )

    phone_number = PhoneNumberField(
        unique=True,
        null=True,
        blank=True,
        verbose_name=_("Phone number"),
    )

    username = models.CharField(
        max_length=150,
        unique=True,
        null=True,
        blank=True,
        verbose_name=_("Username"),
    )

    unique_identifier = models.CharField(
        max_length=50,
        unique=True,
        null=True,
        blank=True,
        verbose_name=_("Unique identifier"),
        help_text=_(
            "Optional identifier used for login instead of email or phone."),
    )

    first_name = models.CharField(
        max_length=100,
        verbose_name=_("First name"),
    )

    last_name = models.CharField(
        max_length=100,
        verbose_name=_("Last name"),
    )

    # Platform-level privilege only
    is_platform_admin = models.BooleanField(
        default=False,
        verbose_name=_("Platform administrator"),
    )

    is_active = models.BooleanField(
        default=True,
        verbose_name=_("Active"),
    )

    is_archived = models.BooleanField(
        default=False,
        verbose_name=_("Archived"),
    )

    is_staff = models.BooleanField(
        default=False,
        verbose_name=_("Member of personnel"),
    )

    first_login = models.DateTimeField(
        blank=True,
        null=True,
        verbose_name=_("First login"),
    )

    last_login = models.DateTimeField(
        blank=True,
        null=True,
        verbose_name=_("Last login"),
    )

    last_logout = models.DateTimeField(
        blank=True,
        null=True,
        verbose_name=_("Last logout"),
    )

    is_online = models.BooleanField(
        default=False,
        verbose_name=_("Online"),
    )
    
    has_changed_password = models.BooleanField(default=False, editable=False)

    default_url = "accounts:user-list"
    detail_url = "accounts:user-detail"
    update_url = "accounts:user-update"
    create_url = "accounts:user-create"

    objects = CustomUserManager()

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = ["first_name", "last_name"]

    model_icon = "fa-solid fa-user"

    class Meta:
        verbose_name = _("User")
        verbose_name_plural = _("Users")

    def __str__(self):
        identifier = self.username or self.unique_identifier or "..."
        return f"{self.first_name} {self.last_name} - @{identifier}"

    def full_name(self):
        return f"{self.first_name} {self.last_name}"

    # ------------------------------------------------
    # VALIDATION
    # ------------------------------------------------

    def clean(self):
        super().clean()

        if not self.email and not self.phone_number and not self.unique_identifier:
            raise ValidationError(
                _("User must have at least one of: email, phone number, or unique identifier.")
            )

    def save(self, *args, **kwargs):
        self.full_clean()
        super().save(*args, **kwargs)

    # ------------------------------------------------
    # ORG-AWARE ROLE HELPERS
    # ------------------------------------------------

    def get_role(self, organization):
        try:
            return self.organization_roles.get(
                organization=organization
            ).role
        except UserOrganizationRole.DoesNotExist:
            return None

    def has_role(self, organization, *roles):
        role = self.get_role(organization)
        return role in roles

    @property
    def role(self):
        """Return the role for the current organization"""
        profile = getattr(self, 'profile', None)
        if profile and profile.current_organization:
            return self.get_role(profile.current_organization)
        return None

    def is_admin_in(self, organization):
        # Platform admin always wins
        if getattr(self, "is_platform_admin", False):
            return True

        return self.has_role(
            organization,
            UserOrganizationRole.Role.ADMIN,
        )

    def is_privileged_in(self, organization):
        return self.has_role(
            organization,
            UserOrganizationRole.Role.ADMIN,
            UserOrganizationRole.Role.SUPERVISOR,
        )


class Profile(OptimizedImageMixin, BaseModel):
    image_fields = ['image',]

    GENDER_CHOICES = (
        ('male', _('M')),
        ('female', _('F')))
    user = models.OneToOneField(
        CustomUser, on_delete=models.CASCADE, related_name='profile', verbose_name=_("User")
    )
    gender = models.CharField(max_length=10, choices=GENDER_CHOICES,
                              blank=True, null=True, verbose_name=_("Gender"))
    image = models.ImageField(
        upload_to='users/profiles', blank=True, null=True, verbose_name=_("Profile picture")
    )
    bio = models.TextField(blank=True, null=True, verbose_name=_("Bio"))

    current_organization = models.ForeignKey("organizations.Organization", blank=True, null=True, on_delete=models.SET_NULL,
                                             related_name="active_profiles", verbose_name=_("Current organization"), editable=False)
    current_organization_role = models.ForeignKey("UserOrganizationRole", blank=True, null=True, on_delete=models.SET_NULL,
                                                  related_name="active_profiles", verbose_name=_("Current organization role"), editable=False)

    model_icon = 'fa-solid fa-id-card'

    class Meta:
        verbose_name = _("User Profile")
        verbose_name_plural = _("Users Profiles")

    def __str__(self):
        return f"{self.user.full_name} profile"


class UserInvitation(BaseModel):

    class Role(models.TextChoices):
        PARENT = "parent", _("Parent")
        CARDHOLDER = "cardholder", _("Cardholder")
        CASHIER = "cashier", _("Cashier")
        VENDOR = "vendor", _("Vendor")
        SUPERVISOR = "supervisor", _("Supervisor")
        ADMIN = "admin", _("Administrator")

    role = models.CharField(max_length=20, choices=Role.choices)

    organization = models.ForeignKey(
        "organizations.Organization", null=True, blank=True, on_delete=models.CASCADE, related_name="user_invitations")

    sender = models.ForeignKey(
        CustomUser, on_delete=models.PROTECT, related_name="user_invitations_sent")

    receiver = models.ForeignKey(CustomUser, null=True, blank=True,
                                 on_delete=models.SET_NULL, related_name="user_invitations_received")

    receiver_email = models.EmailField()

    token = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    used_at = models.DateTimeField(blank=True, null=True)
    expires_at = models.DateTimeField(default=days_before_expirartion)

    model_icon = "fa-solid fa-envelope-circle-check"

    class Meta:
        ordering = ("-created_at",)
        constraints = [
            models.UniqueConstraint(
                fields=["receiver_email", "role"],
                condition=models.Q(used_at__isnull=True),
                name="unique_unused_invite_per_email_role",
            )
        ]

    def accept(self, user: CustomUser):

        if self.used_at is not None:
            raise ValueError("Invitation already used.")
        if timezone.now() > self.expires_at:
            raise ValueError("Invitation expired.")

        self.receiver = user

        orgs = self.organizations.all()

        for org in orgs:
            UserOrganizationRole.objects.update_or_create(
                user=user,
                organization=org,
                defaults={"role": self.role},
            )

        # Set active organization if missing
        if orgs.exists() and not user.profile.current_organization_id:
            user.profile.current_organization = orgs.first()
            user.profile.save(update_fields=["current_organization"])

        self.used_at = timezone.now()
        self.save(update_fields=["receiver", "used_at", "updated_at"])


class UserOrganizationRole(BaseModel):

    class Role(models.TextChoices):
        PARENT = "parent", _("Parent")
        CARDHOLDER = "cardholder", _("Cardholder")
        CASHIER = "cashier", _("Cashier")
        VENDOR = "vendor", _("Vendor")
        SUPERVISOR = "supervisor", _("Supervisor")
        ADMIN = "admin", _("Administrator")

    role = models.CharField(max_length=20, choices=Role.choices)

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="organization_roles")

    organization = models.ForeignKey(
        "organizations.Organization", on_delete=models.CASCADE, related_name="user_roles")

    class Meta:
        unique_together = ("user", "organization")
        verbose_name = _("User organization role")
        verbose_name_plural = _("User organization roles")
        indexes = [
            models.Index(fields=["user", "organization"]),
            models.Index(fields=["organization", "role"]),
        ]

    def __str__(self):
        return f"{self.user} @ {self.organization} → {self.get_role_display()}"
