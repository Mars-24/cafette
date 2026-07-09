from django.db import IntegrityError
from django.utils.translation import gettext_lazy as _
import openpyxl
from django.conf import settings
from django.core.mail import send_mail
from django.template.loader import render_to_string
from django.urls import reverse
from django.utils.html import strip_tags
from django.contrib import messages
from django.utils.translation import gettext as _  # For translation
from accounts.models import CustomUser, UserInvitation
from utils import get_clean_csv_reader


# -------------------------------------------------------------------------
# User Permission Checker
# -------------------------------------------------------------------------
def user_has_permission(action, user, model):
    """
    Generic permission checker.

    Rules:
    - Superuser: always allowed
    - Everyone else (including staff): must have explicit permission
    """
    if not user or not user.is_authenticated:
        return False

    if user.is_superuser:
        return True

    model_name = model._meta.model_name
    app_label = model._meta.app_label
    codename = f"{action}_{model_name}"          # e.g. "change_order"
    full_perm = f"{app_label}.{codename}"        # e.g. "sales.change_order"

    return user.has_perm(full_perm)


def can_user_access_object(user, obj, action="view"):
    if not user or not user.is_authenticated:
        return False

    if user.is_superuser:
        return True

    # Staff must still have explicit permission
    model_name = obj._meta.model_name
    app_label = obj._meta.app_label

    # Map action -> permission codename
    action_map = {
        "view": f"view_{model_name}",
        "change": f"change_{model_name}",
        "delete": f"delete_{model_name}",
        "add": f"add_{model_name}",
    }
    codename = action_map.get(action, f"view_{model_name}")
    full_perm = f"{app_label}.{codename}"

    # Require explicit permission for staff too (your rule)
    if user.is_staff and user.has_perm(full_perm):
        return True

    # Non-staff: require explicit permission as well (strict zero-trust)
    if user.has_perm(full_perm):
        return True

    # Step 1: Direct ownership / connection
    if hasattr(obj, "users") and user in obj.users.all():
        return True

    if hasattr(obj, "user_profiles") and getattr(user, "profile", None) in obj.user_profiles.all():
        return True

    # Step 2: Model-defined connected users
    if hasattr(obj, "get_connected_users") and user in obj.get_connected_users():
        return True

    return False


# -------------------------------------------------------------------------
# User Invitation Email Sender
# -------------------------------------------------------------------------
def send_invitation_email(invitation: UserInvitation, request=None):
    """
    Sends an invitation email for a UserInvitation instance.

    :param invitation: UserInvitation model instance
    :param request: Optional Django request object (to add messages)
    """
    try:
        # Base URL from settings or default
        base_url = getattr(settings, 'SITE_URL',
                           'https://cafette.onrender.com')

        # Invite URL
        invite_url = f"{base_url}{reverse('accounts:signup')}?token={invitation.token}"

        # Role display name
        role_display = dict(UserInvitation.Role.choices).get(
            invitation.role, invitation.role)

        # Prepare context for the email template
        context = {
            'role': role_display,
            'email': invitation.receiver_email,
            'platform_logo': f"{base_url}/static/imgs/brand/logo.png",
            'invite_url': invite_url,
            # Optional: list of granted organizations names
            'organization': invitation.organizations.name,
        }

        # Email subject
        subject = _("You have been invited to join the cafette Platform as a {}").format(
            role_display)

        # Template for user invitations
        template_name = 'accounts/emails/user_invitation.html'

        # Render HTML and plain text
        html_message = render_to_string(template_name, context)
        plain_message = strip_tags(html_message)

        # Send email
        send_mail(
            subject,
            plain_message,
            'noreply@cafette.escale-africaine.com',
            [invitation.receiver_email],
            html_message=html_message,
        )

        if request:
            messages.success(
                request,
                _("Invitation email sent successfully to {}.").format(
                    invitation.receiver_email)
            )

        print(
            f"User invitation email sent to {invitation.receiver_email} successfully.")

    except Exception as e:
        if request:
            messages.error(request, _(
                "Error sending invitation email: {}.").format(str(e)))
        print(f"Error sending user invitation email: {str(e)}")


def export_invitations_to_excel():

    base_url = getattr(settings, "SITE_URL", "https://cafette.onrender.com")

    invitations = UserInvitation.objects.filter(used_at__isnull=True)

    workbook = openpyxl.Workbook()
    sheet = workbook.active
    sheet.title = "Invitations"

    # Header row
    headers = [
        "Email",
        "Role",
        "Organization",
        "Invitation Link",
        "Expiration Date",
    ]

    sheet.append(headers)

    role_map = dict(UserInvitation.Role.choices)

    for invitation in invitations:

        invite_url = f"{base_url}{reverse('accounts:signup')}?token={invitation.token}"

        sheet.append([
            invitation.receiver_email,
            role_map.get(invitation.role, invitation.role),
            invitation.organization.name if invitation.organization else "",
            invite_url,
            invitation.expires_at.strftime("%Y-%m-%d"),
        ])

    return workbook


def import_users_from_csv(file):
    created_count = 0

    for row in get_clean_csv_reader(file):

        email = row.get("email")
        if not email:
            continue

        # Avoid duplicates
        if CustomUser.objects.filter(email=email).exists():
            print(f"User already exists: {email}")
            continue

        try:
            user = CustomUser.objects.create_user(
                email=email,
                username=row.get("username") or None,
                first_name=row.get("first_name") or "",
                last_name=row.get("last_name") or "",
                password="ChangeMe123!",  # temporary password
            )

            # Staff flag
            if str(row.get("is_staff")).lower() == "true":
                user.is_staff = True
                user.save()
                
            # Platform admin flag
            if str(row.get("is_platform_admin")).lower() == "true":
                user.is_platform_admin = True
                user.is_staff = True
                user.save()

            created_count += 1

        except IntegrityError:
            print(f"Failed to create user: {email}")

    return created_count




