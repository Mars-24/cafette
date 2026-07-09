import time
from django.core.management.base import BaseCommand
from django.utils import timezone
from django.core.cache import cache

from cards.models import CardRecharge
from cards.utils import verify_fedapay_txn
from base.utils import export_and_email_data


def is_weekday():
    return timezone.localtime().weekday() < 5


def is_work_hours():
    now = timezone.localtime()
    return 7 <= now.hour < 19


def is_end_of_day_export():
    now = timezone.localtime()
    return now.hour == 23 and now.minute == 59


class Command(BaseCommand):

    help = "Runs Fedapay verification + export scheduler"

    def handle(self, *args, **kwargs):

        self.stdout.write("🚀 Scheduler started...")

        while True:

            try:
                now = timezone.localtime()

                # =========================
                # 1. HOURLY WORKFLOW (7am–7pm weekdays)
                # =========================
                if is_weekday() and is_work_hours():

                    if cache.add("fedapay:hourly_lock", "1", timeout=3600):

                        self.stdout.write(
                            f"[{now}] Running hourly verify + export..."
                        )

                        recharges = CardRecharge.objects.filter(
                            payment_method="mobile"
                        ).values_list("reference", flat=True)

                        for ref in recharges:
                            if ref:
                                verify_fedapay_txn(ref)

                        export_and_email_data()

                        self.stdout.write("✔ Hourly job done")

                # =========================
                # 2. DAILY FINAL EXPORT (23:59)
                # =========================
                if is_end_of_day_export():

                    if cache.add("fedapay:daily_lock", "1", timeout=86400):

                        self.stdout.write(
                            f"[{now}] Running FINAL daily export..."
                        )

                        export_and_email_data()

                        self.stdout.write("✔ Daily export done")

                # sleep 60 seconds
                time.sleep(60)

            except Exception as e:

                self.stderr.write(f"Scheduler error: {str(e)}")
                time.sleep(60)

# production bash command
# nohup python manage.py start_fedapay_scheduler &