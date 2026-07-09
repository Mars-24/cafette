from django.conf import settings
from django.db import models
from django.forms import ValidationError
from django.utils.translation import gettext_lazy as _
from accounts.models import UserOrganizationRole
from base.models import ActivatableModel


class StaffProfile(ActivatableModel):
    """
    Unified platform staff model.
    Covers Vendors, Cashiers, Supervisors, etc.
    """

    user = models.OneToOneField(settings.AUTH_USER_MODEL, blank=True, null=True, editable=False,
                                on_delete=models.PROTECT, related_name="staff_profile", verbose_name=_("User"))
    # Piggybacked from user
    first_name = models.CharField(
        max_length=150, blank=True, null=True, editable=False, verbose_name=_("First Name"))

    last_name = models.CharField(
        max_length=150, blank=True, null=True, editable=False, verbose_name=_("Last Name"))

    # Email required (NOT nullable)
    email = models.EmailField(unique=True, verbose_name=_("Email"))

    employee_id = models.CharField(max_length=50, blank=True, null=True,
                                   unique=True, db_index=True, verbose_name=_("Employee Code"))

    notes = models.TextField(blank=True, null=True,
                             verbose_name=_("Internal Notes"))

    organizations = models.ManyToManyField(
        "organizations.Organization", blank=True, related_name="staff_profiles", verbose_name=_("Allowed Orgaizations"))

    model_icon = "fa-solid fa-users"

    class Meta:
        verbose_name = _("Staff Profile")
        verbose_name_plural = _("Staff Profiles")

    def __str__(self):
            role = self.current_role_display or "No role"
            return f"{role}: {self.full_name} ({self.employee_id or 'no id'})"

    @property
    def full_name(self):
        # Prefer first/last name on StaffProfile, fallback to linked user
        if self.first_name or self.last_name:
            return f"{self.first_name or ''} {self.last_name or ''}".strip()
        if self.user:
            return self.user.full_name
        return "Unnamed"

    @property
    def current_role(self):
        """
        Returns the UserOrganizationRole for the current organization.
        Falls back to None if user or organization is missing.
        """
        if not self.user or not getattr(self.user.profile, "current_organization", None):
            return None
        return self.user.organization_roles.filter(
            organization=self.user.profile.current_organization
        ).first()

    @property
    def current_role_display(self):
        role_obj = self.current_role
        return role_obj.get_role_display() if role_obj else None

    # Dynamic boolean properties
    @property
    def is_vendor(self):
        return self.current_role.role == UserOrganizationRole.Role.VENDOR if self.current_role else False

    @property
    def is_cashier(self):
        return self.current_role.role == UserOrganizationRole.Role.CASHIER if self.current_role else False

    @property
    def is_supervisor(self):
        return self.current_role.role == UserOrganizationRole.Role.SUPERVISOR if self.current_role else False

    def save(self, *args, **kwargs):
        """
        Auto-populate name and email from related User if not explicitly provided.
        Prevent changing the linked user once set.
        """

        if self.user:
            # Always sync email from user
            self.email = self.user.email

            # Copy names if missing
            if not self.first_name:
                self.first_name = self.user.first_name or None
            if not self.last_name:
                self.last_name = self.user.last_name or None

        # ✅ SAFE check (fix)
        if self.pk and not self._state.adding:
            old_user_id = (
                StaffProfile.objects
                .filter(pk=self.pk)
                .values_list("user_id", flat=True)
                .first()
            )

            if old_user_id and old_user_id != self.user_id:
                raise ValidationError("Cannot change the linked user once set")

        super().save(*args, **kwargs)