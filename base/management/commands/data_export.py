from django.core.management.base import BaseCommand
from base.scheduler import run_scheduler


class Command(BaseCommand):
    help = "Run hourly export scheduler"

    def handle(self, *args, **kwargs):
        run_scheduler()