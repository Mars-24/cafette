from import_export import fields
from import_export.widgets import ForeignKeyWidget
from django.utils.translation import gettext_lazy as _
from django.contrib.auth import get_user_model
from base.resources import BaseResource
from .models import (
    CustomUser,
    Profile,
    UserInvitation,
    UserOrganizationRole,
)
from organizations.models import Organization

User = get_user_model()


# -------------------------------
# CustomUser Resource
# -------------------------------
class CustomUserResource(BaseResource):
    class Meta(BaseResource.Meta):
        model = CustomUser
        import_id_fields = ("email",)
        fields = (
            "id",
            "created_at_date",
            "created_at_time",
            "email",
            "username",
            "first_name",
            "last_name",
            "phone_number",
            "is_active",
            "is_staff",
            "is_platform_admin",
        )
        export_order = fields
        # Optionally, you can add verbose column names for translation
        column_names = {
            "created_at_date": _("Created date"),
            "created_at_time": _("Created time"),
            "email": _("Email"),
            "username": _("Username"),
            "first_name": _("First name"),
            "last_name": _("Last name"),
            "phone_number": _("Phone number"),
            "is_active": _("Active"),
            "is_staff": _("Staff"),
            "is_platform_admin": _("Platform admin"),
        }


# -------------------------------
# Profile Resource
# -------------------------------
class ProfileResource(BaseResource):
    user = fields.Field(
        column_name=_("User email"),
        attribute="user",
        widget=ForeignKeyWidget(CustomUser, "email")
    )

    # current_organization = fields.Field(
    #     column_name=_("Current organization"),
    #     attribute="current_organization",
    #     widget=ForeignKeyWidget(Organization, "slug")
    # )

    class Meta(BaseResource.Meta):
        model = Profile
        import_id_fields = ("user",)
        fields = (
            "id",
            "created_at_date",
            "created_at_time",
            "user",
            "gender",
            "bio",
            "current_organization",
        )
        export_order = fields


# -------------------------------
# UserInvitation Resource
# -------------------------------
class UserInvitationResource(BaseResource):
    organization = fields.Field(
        column_name=_("Organization"),
        attribute="organization",
        widget=ForeignKeyWidget(Organization, "slug")
    )

    sender = fields.Field(
        column_name=_("Sender email"),
        attribute="sender",
        widget=ForeignKeyWidget(CustomUser, "email")
    )

    receiver = fields.Field(
        column_name=_("Receiver email"),
        attribute="receiver",
        widget=ForeignKeyWidget(CustomUser, "email")
    )

    class Meta(BaseResource.Meta):
        model = UserInvitation
        import_id_fields = ("token",)
        fields = (
            "id",
            "created_at_date",
            "created_at_time",
            "organization",
            "sender",
            "receiver",
            "receiver_email",
            "role",
            "used_at",
            "expires_at",
        )
        export_order = fields


# -------------------------------
# UserOrganizationRole Resource
# -------------------------------
class UserOrganizationRoleResource(BaseResource):
    user = fields.Field(
        column_name=_("User email"),
        attribute="user",
        widget=ForeignKeyWidget(CustomUser, "email")
    )

    organization = fields.Field(
        column_name=_("Organization"),
        attribute="organization",
        widget=ForeignKeyWidget(Organization, "slug")
    )

    class Meta(BaseResource.Meta):
        model = UserOrganizationRole
        import_id_fields = ("user", "organization")
        fields = (
            "id",
            "created_at_date",
            "created_at_time",
            "user",
            "organization",
            "role",
        )
        export_order = fields
