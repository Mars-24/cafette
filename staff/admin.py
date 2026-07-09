from django.contrib import admin
from .models import StaffProfile


@admin.register(StaffProfile)
class StaffProfileAdmin(admin.ModelAdmin):
    search_fields = [
        "employee_id",
        "email",
        "first_name",
        "last_name",
        "user__username",
        "user__first_name",
        "user__last_name",
        "user__email",
        "user__phone_number",
        "notes",
    ]

    list_filter = [
        # "organization",
        "is_active",
    ]

    list_display = [
        "user",
        "employee_id",
        "email",
        "is_active",
    ]

    ordering = ["user__last_name",]

    autocomplete_fields = ["user"]
