from django.contrib.admin import SimpleListFilter
from django.contrib import admin
from .models import *


@admin.register(Organization)
class OrganizationAdmin(admin.ModelAdmin):
    search_fields = [
        "name",
        "slug",
        "email",
        "phone_number",
        "address",
        "card_prefix",
    ]

    list_filter = [
        "organization_type",
        "currency",
        "is_active",
    ]

    list_display = [
        "name",
        "organization_type",
        "card_prefix",
        "currency",
        "email",
        "phone_number",
        "is_active",
    ]


@admin.register(Family)
class FamilyAdmin(admin.ModelAdmin):
    search_fields = [
        "name",
        "qr_code_token",
        "organization__name",
        "organization__slug",
    ]

    list_filter = [
        "organization",
        "is_active",
        "created_at",
    ]

    list_display = [
        "name",
        "organization",
        "is_active",
        "created_at",
        # "qr_code_token",
    ]


@admin.register(ParentProfile)
class ParentProfileAdmin(admin.ModelAdmin):

    search_fields = [
        "last_name",
        "first_name",
        "allergies",
        "email",
        "phone_number",
        "user__username",
        "user__email",
        "card_accounts__card_number",
        "card_accounts__holder_first_name",
        "card_accounts__holder_last_name",
    ]

    list_filter = [
        "is_active",
        "gender",
    ]

    list_display = [
        "last_name",
        "first_name",
        "gender",
        "email",
        "children_count",
        # "allergies",
        "is_active",
    ]

    autocomplete_fields = ["user", "card_accounts"]

    def children_count(self, obj):
        return obj.card_accounts.count()
    children_count.short_description = "Children"


@admin.register(StudentProfile)
class StudentProfileAdmin(admin.ModelAdmin):

    search_fields = [
        "student_id",
        "parent_email_list",
        "last_name",
        "first_name",
        "allergies",
        "email",
        "phone_number",
        "user__username",
        "user__email",
        "card_account__card_number",
        "card_account__holder_first_name",
        "card_account__holder_last_name",
        "classroom__name",
    ]

    list_filter = [
        "classroom",
        "is_active",
        "gender",
    ]

    list_display = [
        # "organization",
        "student_id",
        "last_name",
        "first_name",
        "parent_email_list",
        "gender",
        "classroom",
        "card_account_number",
        "allergies",
        "is_active",
    ]

    autocomplete_fields = ["user", "card_account", "classroom"]


class DepartmentFilter(SimpleListFilter):
    title = "Department"
    parameter_name = "department"

    def lookups(self, request, model_admin):
        qs = model_admin.get_queryset(request)

        departments = (
            qs.values_list("department", flat=True)
            .exclude(department__isnull=True)
            .exclude(department="")
            .distinct()
            .order_by("department")
        )

        return [(d, d) for d in departments]

    def queryset(self, request, queryset):
        if self.value():
            return queryset.filter(department=self.value())
        return queryset


@admin.register(EmployeeProfile)
class EmployeeProfileAdmin(admin.ModelAdmin):

    search_fields = [
        "employee_id",
        "department",
        "last_name",
        "first_name",
        "allergies",
        "email",
        "phone_number",
        "user__username",
        "user__email",
        "card_account__card_number",
        "card_account__holder_first_name",
        "card_account__holder_last_name",
    ]

    list_filter = [
        DepartmentFilter,
        "is_active",
        "gender",
    ]

    list_display = [
        # "organization",
        # "employee_id",
        "last_name",
        "first_name",
        "gender",
        "department",
        "allergies",
        "card_account_number",
        "is_active",
    ]

    autocomplete_fields = ["user", "card_account"]


@admin.register(Classroom)
class ClassroomAdmin(admin.ModelAdmin):
    # Fields to search by
    search_fields = [
        "name",
        "description",
        "note",
    ]

    # Filters for the sidebar
    list_filter = [
        "education_level",
        "is_graduation_class",
    ]

    # Columns to display in the list view
    list_display = [
        # "organization",
        "name",
        "education_level",
        "is_graduation_class",
        "class_size",
    ]

    # Optional: make certain fields editable directly in list view
    list_editable = [
        "is_graduation_class",
    ]

    # Optional: add ordering
    ordering = ("education_level", "name")

    # Optional: display a readonly property like class_size
    readonly_fields = ["class_size"]


@admin.register(ParentAccountCredential)
class ParentAccountCredentialAdmin(admin.ModelAdmin):
    # Fields to search by
    search_fields = [
        "identifier",
        "parent__last_name",
        "parent__first_name",
        "user__username",
    ]

    # Filters for the sidebar
    list_filter = [
        # "organization",
        "created_at",
        "exported_at",
    ]

    # Columns to display in the list view
    list_display = [
        "parent",
        "user",
        "organization",
        "identifier",
        "created_at",
        "exported_at",
    ]

    # Optional: add ordering
    ordering = ("-created_at",)

    # Optional: display readonly fields
    readonly_fields = [
        "created_at",
        "exported_at",
        "token",
        "password",  # consider hiding password in admin for security
    ]

    # Optional: add an action to mark as exported
    actions = ["mark_selected_exported"]

    def mark_selected_exported(self, request, queryset):
        updated = queryset.update(exported_at=timezone.now())
        self.message_user(request, f"{updated} account(s) marked as exported.")
    mark_selected_exported.short_description = "Mark selected accounts as exported"


@admin.register(EmployeeAccountCredential)
class EmployeeAccountCredentialAdmin(admin.ModelAdmin):
    # Fields to search by
    search_fields = [
        "identifier",
        "employee__last_name",
        "employee__first_name",
        "user__username",
    ]

    # Filters for the sidebar
    list_filter = [
        # "organization",
        "created_at",
        "exported_at",
    ]

    # Columns to display in the list view
    list_display = [
        "employee",
        "user",
        "organization",
        "identifier",
        "created_at",
        "exported_at",
    ]

    # Optional: add ordering
    ordering = ("-created_at",)

    # Optional: display readonly fields
    readonly_fields = [
        "created_at",
        "exported_at",
        "token",
        "password",  # consider hiding password in admin for security
    ]

    # Optional: add an action to mark as exported
    actions = ["mark_selected_exported"]

    def mark_selected_exported(self, request, queryset):
        updated = queryset.update(exported_at=timezone.now())
        self.message_user(request, f"{updated} account(s) marked as exported.")
    mark_selected_exported.short_description = "Mark selected accounts as exported"