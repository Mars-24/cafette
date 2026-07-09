from django.core.management.base import BaseCommand
from django.apps import apps
from django.db import transaction


class Command(BaseCommand):
    help = "Delete all data except specified models"

    # MODELS TO KEEP
    KEEP_MODELS = {
        "auth.Permission",
        "contenttypes.ContentType",
        "accounts.CustomUser",
        "accounts.Profile",
        "accounts.UserOrganizationRole",
        "cards.CardAccount",
        "organizations.Organization",
        "organizations.Family",
        "organizations.ParentProfile",
        "organizations.StudentProfile",
        "organizations.EmployeeProfile",
        "organizations.Classroom",
        "staff.StaffProfile",
        "stores.Store",
        "stores.ProductCategory",
        "stores.ProductSubcategory",
        "stores.Product",
        "stores.ProductStock",
    }

    def handle(self, *args, **kwargs):
        all_models = apps.get_models()

        models_to_delete = []

        for model in all_models:
            model_label = f"{model._meta.app_label}.{model.__name__}"

            if model_label not in self.KEEP_MODELS:
                models_to_delete.append(model)

        self.stdout.write(self.style.WARNING("Starting quasi wipe..."))

        with transaction.atomic():
            for model in models_to_delete:
                model_label = f"{model._meta.app_label}.{model.__name__}"
                count, _ = model.objects.all().delete()

                self.stdout.write(
                    f"Deleted {count} rows from {model_label}"
                )

        self.stdout.write(self.style.SUCCESS("Database quasi wipe complete."))