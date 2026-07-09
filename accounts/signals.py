from django.contrib.auth.signals import user_logged_in
from django.db.models.signals import post_save
from django.dispatch import receiver
from django.db import transaction
from accounts.models import CustomUser, Profile, UserInvitation, UserOrganizationRole
from accounts.utils import send_invitation_email
from staff.models import StaffProfile
from django.core.exceptions import PermissionDenied
from django.contrib.auth import get_user_model
User = get_user_model()

import logging
logger = logging.getLogger(__name__)

# Create or update profile after user creation
@receiver(post_save, sender=CustomUser)
def create_or_update_user_profile(sender, instance, created, **kwargs):
    """
    Ensure every user has a Profile with a sensible current_organization.
    """
    profile, created = Profile.objects.get_or_create(
        user=instance,
        defaults={"current_organization": None},
    )
    if not created and not profile.current_organization:
        orgs = instance.organization_roles.all()
        if orgs.exists():
            profile.current_organization = orgs.first().organization
            profile.save(update_fields=["current_organization"])


# Ensure current_organization is set on login
@receiver(user_logged_in)
def set_default_current_organization(sender, user, request, **kwargs):
    """
    On login, ensure the user's profile has a current_organization.

    - Non-privileged users: always fixed to their profile.current_organization
    - Privileged users: if not set, pick first allowed_organization
    """
    profile = getattr(user, "profile", None)
    if not profile:
        return

    # If already set, nothing to do
    if profile.current_organization:
        return

    # Fetch organizations user has roles in
    org_roles = user.organization_roles.all()

    if not org_roles.exists():
        raise PermissionDenied("User has no assigned organizations.")

    first_org = org_roles.first().organization
    if not user.is_privileged_in(first_org):
        profile.current_organization = first_org
        org_role = UserOrganizationRole.objects.filter(
            user=user, organization=profile.current_organization
        ).first()
        if org_role:
            profile.current_organization_role = org_role
        profile.save(update_fields=["current_organization", "current_organization_role"])
        return

    # Privileged users: if not set, pick the first org from the roles
    profile.current_organization = org_roles.first().organization
    org_role = UserOrganizationRole.objects.filter(
        user=user, organization=profile.current_organization
    ).first()
    if org_role:
        profile.current_organization_role = org_role
    profile.save(update_fields=["current_organization", "current_organization_role"])


@receiver(user_logged_in)
def bind_staff_profile_on_login(sender, user, request, **kwargs):
    """
    On login, attempt to find a StaffProfile matching the user's email.
    - Bind the StaffProfile to the user if not already linked.
    - Add organizations from UserOrganizationRole to StaffProfile.organizations.
    """
    if not user.email:
        return  # Cannot match without email

    try:
        with transaction.atomic():
            # Try to find a StaffProfile with the same email
            staff_profile = StaffProfile.objects.filter(email=user.email).first()
            if not staff_profile:
                return  # No matching staff profile

            # Bind profile to user if not yet bound
            if staff_profile.user is None:
                staff_profile.user = user
                staff_profile.first_name = user.first_name
                staff_profile.last_name = user.last_name
                staff_profile.save(update_fields=["user", "first_name", "last_name"])

            # Ensure all UserOrganizationRole orgs are added to the staff profile
            user_orgs = UserOrganizationRole.objects.filter(user=user).values_list("organization", flat=True)
            if user_orgs:
                existing_orgs = staff_profile.organizations.values_list("id", flat=True)
                orgs_to_add = set(user_orgs) - set(existing_orgs)
                if orgs_to_add:
                    staff_profile.organizations.add(*orgs_to_add)
    except Exception as e:
        # Optional: log the exception for debugging
        logger.warning(f"Failed to bind staff profile for user {user.email}: {e}")
        
        
# Ensure invitation email is sent on creation of invitation object
# @receiver(post_save, sender=UserInvitation)
# def send_user_invitation_email_on_create(sender, instance, created, **kwargs):
#     """
#     Send an invitation email once the UserInvitation is created (if not used).
#     """
#     if created and instance.used_at is None:
#         send_invitation_email(instance)
