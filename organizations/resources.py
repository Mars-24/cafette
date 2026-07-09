from import_export.widgets import ManyToManyWidget
from import_export import resources, fields
from import_export.widgets import ForeignKeyWidget
from django.contrib.auth import get_user_model
from base.resources import BaseResource, TenantForeignKeyWidget
from .models import (
    Organization,
    Family,
    ParentProfile,
    StudentProfile,
    EmployeeProfile,
    Classroom,
)
from cards.models import CardAccount

User = get_user_model()


class OrganizationResource(resources.ModelResource):
    """
    Organization is tenant root.
    Should only be importable by platform admins.
    """

    def before_import(self, dataset, using_transactions, dry_run, **kwargs):
        if not self.request.user.is_platform_admin:
            raise PermissionError(
                "Only platform admins can import organizations.")

    class Meta:
        model = Organization
        import_id_fields = ("slug",)
        fields = (
            "name",
            "slug",
            "organization_type",
            "email",
            "phone_number",
            "address",
            "is_active",
            "card_prefix",
            "currency",
            "low_balance_threshold",
        )
        export_order = fields


# =========================================================
# Organization Resource (Platform Admin Only)
# =========================================================
class OrganizationResource(resources.ModelResource):

    def before_import(self, dataset, using_transactions, dry_run, **kwargs):
        request = kwargs.get("request", None)
        if not request or not request.user.is_platform_admin:
            raise PermissionError(
                "Only platform admins can import organizations."
            )

    class Meta:
        model = Organization
        import_id_fields = ("slug",)
        fields = (
            "name",
            "slug",
            "organization_type",
            "email",
            "phone_number",
            "address",
            "is_active",
            "card_prefix",
            "currency",
            "low_balance_threshold",
        )
        export_order = fields


# =========================================================
# Classroom
# =========================================================
class ClassroomResource(BaseResource):

    class Meta(BaseResource.Meta):
        model = Classroom
        import_id_fields = ("id",)
        fields = (
            "id",
            "education_level",
            "name",
            "description",
            "note",
            "is_graduation_class",
        )
        export_order = fields


# =========================================================
# Family
# =========================================================
class FamilyResource(BaseResource):

    parents = fields.Field(
        column_name="parent_emails",
        attribute="parents",
        widget=ManyToManyWidget(
            ParentProfile,
            field="email",
            separator=",",
        ),
    )

    students = fields.Field(
        column_name="student_ids",
        attribute="students",
        widget=ManyToManyWidget(
            StudentProfile,
            field="student_id",
            separator=",",
        ),
    )

    class Meta(BaseResource.Meta):
        model = Family
        import_id_fields = ("id",)
        fields = (
            "id",
            "name",
            "parents",
            "students",
            "is_active",
        )
        export_order = fields


# =========================================================
# ParentProfile (NO user field)
# =========================================================
class ParentProfileResource(BaseResource):

    card_accounts = fields.Field(
        column_name="card_numbers",
        attribute="card_accounts",
        widget=ManyToManyWidget(
            CardAccount,
            field="card_number",
            separator=",",
        ),
    )

    class Meta(BaseResource.Meta):
        model = ParentProfile
        import_id_fields = ("id",)
        fields = (
            "id",
            "first_name",
            "last_name",
            "email",
            "gender",
            "phone_number",
            "allergies",
            "card_accounts",
            "is_active",
        )
        export_order = fields


# =========================================================
# StudentProfile (NO user field)
# =========================================================
class StudentProfileResource(BaseResource):

    card_account = fields.Field(
        column_name="card_number",
        attribute="card_account",
        widget=TenantForeignKeyWidget(
            CardAccount,
            "card_number",
        ),
    )

    classroom = fields.Field(
        column_name="classroom_name",
        attribute="classroom",
        widget=TenantForeignKeyWidget(
            Classroom,
            "name",
        ),
    )

    class Meta(BaseResource.Meta):
        model = StudentProfile
        import_id_fields = ("id",)
        fields = (
            "id",
            "first_name",
            "last_name",
            "email",
            "gender",
            "phone_number",
            "card_account",
            "classroom",
            "student_id",
            "parent_email_list",
            "allergies",
            "is_active",
        )
        export_order = fields


# =========================================================
# EmployeeProfile (NO user field)
# =========================================================
class EmployeeProfileResource(BaseResource):

    card_account = fields.Field(
        column_name="card_number",
        attribute="card_account",
        widget=TenantForeignKeyWidget(
            CardAccount,
            "card_number",
        ),
    )

    class Meta(BaseResource.Meta):
        model = EmployeeProfile
        import_id_fields = ("id",)
        fields = (
            "id",
            "first_name",
            "last_name",
            "email",
            "gender",
            "phone_number",
            "card_account",
            "employee_id",
            "department",
            "allergies",
            "is_active",
        )
        export_order = fields
