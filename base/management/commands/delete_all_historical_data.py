from django.core.management.base import BaseCommand
from django.apps import apps
from simple_history.models import HistoricalRecords

class Command(BaseCommand):
    help = "Delete all historical data for models that have history tracking"

    def handle(self, *args, **kwargs):
        # Get all models in your app
        all_models = apps.get_models()

        # Filter models that use HistoricalRecords (i.e., models with historical tracking)
        historical_models = [model for model in all_models if hasattr(model, 'history')]

        # Iterate over historical models and delete their historical data
        total_deleted = 0

        for model in historical_models:
            # Get the historical records and delete them
            historical_data_count, _ = model.history.all().delete()

            total_deleted += historical_data_count
            self.stdout.write(self.style.SUCCESS(f"Deleted {historical_data_count} historical records for {model.__name__}"))

        self.stdout.write(self.style.SUCCESS(f"Total historical records deleted: {total_deleted}"))