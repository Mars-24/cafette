from import_export import fields
from import_export.widgets import ForeignKeyWidget, ManyToManyWidget
from django.contrib.auth import get_user_model
from base.resources import BaseResource
from .models import StaffProfile
from organizations.models import Organization

User = get_user_model()


class StaffProfileResource(BaseResource):

    user = fields.Field(
        column_name="user_email",
        attribute="user",
        widget=ForeignKeyWidget(User, "email"),
    )

    organizations = fields.Field(
        column_name="organizations",
        attribute="organizations",
        widget=ManyToManyWidget(Organization, field="slug", separator=","),
    )

    class Meta(BaseResource.Meta):
        model = StaffProfile
        import_id_fields = ("email",)  # natural unique key
        fields = (
            "id",
            "email",
            "user",
            "first_name",
            "last_name",
            "employee_id",
            "notes",
            "organizations",
            "is_active",
        )
        export_order = fields
