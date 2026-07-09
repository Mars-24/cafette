from django.utils import timezone
from django.contrib import admin
from django.utils.translation import gettext_lazy as _
from .models import *


class PermissionCodenamePrefixFilter(admin.SimpleListFilter):
    title = "Permission Type"
    parameter_name = "codename_prefix"

    PREFIXES = [
        ("add", "Add"),
        ("change", "Change"),
        ("delete", "Delete"),
        ("import", "Import"),
        ("export", "Export"),
        ("manage", "Manage"),
    ]

    def lookups(self, request, model_admin):
        return self.PREFIXES

    def queryset(self, request, queryset):
        if self.value():
            return queryset.filter(codename__startswith=self.value())
        return queryset


@admin.register(PermissionProxy)
class PermissionProxyAdmin(admin.ModelAdmin):
    search_fields = (
        "name",
        "codename",
        "content_type__app_label",
        "content_type__model",
    )

    list_display = (
        "app",
        "model",
        "name",
        "codename",
    )

    list_filter = (
        PermissionCodenamePrefixFilter,
        "content_type__app_label",
        "content_type__model",
    )

    ordering = ("name",)

    # ====== Custom display fields ======

    @admin.display(description="App")
    def app(self, obj):
        return obj.content_type.app_label

    @admin.display(description="Model")
    def model(self, obj):
        return obj.content_type.model


@admin.register(CustomUser)
class CustomUserAdmin(admin.ModelAdmin):
    # Fields to search in the admin interface
    search_fields = (
        "username",
        "first_name",
        "last_name",
        "email",
        "phone_number",
        "unique_identifier",
    )

    # Fields to display in the list view
    list_display = (
        "full_name",
        "email",
        "phone_number",
        "unique_identifier",
        "is_online",
        "last_login",
        "is_staff",
        # "groups",
    )

    # Fields to filter by in the admin interface
    list_filter = (
        "is_staff",
        "is_active",
        "is_online",
        "has_changed_password",
        "created_at",
        # "groups",
    )

    # Default ordering of records
    ordering = ("last_name",)

    # Fields to be read-only in the admin interface
    readonly_fields = (
        "last_login",
        "last_logout",
    )

    # Grouping fields in sections (fieldsets)
    fieldsets = (
        (_("Identity"), {
            "fields": (
                "username",
                "first_name",
                "last_name",
            )
        }),
        (_("Contact"), {
            "fields": (
                "email",
                "phone_number",
            )
        }),
        (_("Access & Status"), {
            "fields": (
                "is_active",
                "is_online",
                "is_platform_admin",
                "groups",
            )
        }),
        (_("Activity"), {
            "fields": (
                "last_login",
                "last_logout",
            )
        }),
    )

    # Allows filtering of many-to-many fields
    filter_horizontal = (
        "groups",
        "user_permissions",
    )

    # Computed field for displaying full name
    def full_name(self, obj):
        return f"{obj.first_name} {obj.last_name}"

    full_name.short_description = _("Full name")

    # You can add custom methods to display the user's role, if needed, based on the UserOrganizationRole model.
    def role(self, obj):
        # Assuming the role is tied to the user-organization relationship
        user_role = UserOrganizationRole.objects.filter(user=obj).first()
        if user_role:
            return user_role.get_role_display()  # Assuming `get_role_display()` works based on the `Role` choices
        return _("No role assigned")

    role.short_description = _("Role")


admin.site.register(Profile)


@admin.register(UserInvitation)
class UserInvitationAdmin(admin.ModelAdmin):
    # Fields to search in the admin interface
    search_fields = (
        "receiver_email",
        "sender__username",
        "sender__email",
        "receiver__username",
        "token",
    )

    # Fields to display in the list view
    list_display = (
        "receiver_email",
        "role",
        "organization",
        "sender",
        "status",
        "expires_at",
        "used_at",
    )

    # Fields to filter by in the admin interface
    list_filter = (
        "role",
        "organization",
        "expires_at",
        "used_at",
    )

    # Default ordering of records
    ordering = ("-created_at",)

    # Fields to be read-only in the admin interface
    readonly_fields = (
        "token",
        "used_at",
        "created_at",
        "updated_at",
    )

    # Grouping fields in sections
    fieldsets = (
        (_("Invitation Details"), {
            "fields": ("role", "receiver_email", "sender", "receiver")
        }),
        (_("Organization Access"), {
            "fields": ("organization",)
        }),
        (_("Lifecycle"), {
            "fields": ("token", "expires_at", "used_at")
        }),
        (_("Metadata"), {
            "fields": ("created_at", "updated_at")
        }),
    )

    # ---------- Computed columns ----------

    def status(self, obj):
        """
        Returns the invitation status:
        - 'Used' if used_at is set
        - 'Expired' if expires_at has passed
        - 'Pending' otherwise
        """
        now = timezone.now()

        if obj.used_at:
            return _("Used")
        if obj.expires_at and obj.expires_at < now:
            return _("Expired")
        return _("Pending")

    status.short_description = _("Status")


@admin.register(UserOrganizationRole)
class UserOrganizationRoleAdmin(admin.ModelAdmin):
    # Searchable fields
    search_fields = (
        "user__username",
        "user__email",
        "organization__name",
    )

    # Columns displayed in list view
    list_display = (
        "user",
        "organization",
        "role",
    )

    # Filters in sidebar
    list_filter = (
        "role",
        "organization",
    )

    # Ordering
    ordering = ("organization", "role", "user__username")

    # Grouping fields in form view
    fieldsets = (
        (_("User Information"), {
            "fields": ("user",)
        }),
        (_("Organization Role"), {
            "fields": ("organization", "role")
        }),
    )

    # Optional: prevent editing user/org combo once created
    readonly_fields = ()

    def get_readonly_fields(self, request, obj=None):
        # Prevent changing user/org after creation
        if obj:
            return ("user", "organization")
        return self.readonly_fields

