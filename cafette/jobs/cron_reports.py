# cron_reports.py
from django.conf import settings
from django.utils import timezone
from cards.services.finance_exporters import export_recharges_by_org
# from stores.jobs.sales_exporter import export_sales_by_org
from base.utils import send_files_via_email

DEFAULT_REPORT_EMAIL = getattr(settings, "TEST_RECIPIENT_EMAIL", None)


def send_hourly_reports(recipients: list = None):
    """
    Send hourly recharge & sales reports.
    - If recipients list is provided, send there.
    - Otherwise, use DEFAULT_REPORT_EMAIL from settings.
    """
    now_str = timezone.now().strftime("%Y-%m-%d_%H-%M")
    attachments = []

    # 1️⃣ Recharges
    recharge_exports = export_recharges_by_org()
    for org, data in recharge_exports.items():
        attachments.append({
            "filename": f"Recharges_{org}_{now_str}.csv",
            "content": data,
            "mimetype": "text/csv",
        })

    # 2️⃣ Sales
    # sales_exports = export_sales_by_org()
    # for org, data in sales_exports.items():
    #     attachments.append({
    #         "filename": f"Sales_{org}_{now_str}.csv",
    #         "content": data,
    #         "mimetype": "text/csv",
    #     })

    if not attachments:
        print(f"[INFO] No data to send at {now_str}, skipping email.")
        return

    # Use default recipient if none provided
    if recipients is None:
        if DEFAULT_REPORT_EMAIL:
            recipients = [DEFAULT_REPORT_EMAIL]
        else:
            print("[ERROR] No recipients specified and no default. Aborting.")
            return

    send_files_via_email(
        subject=f"Hourly Reports ({now_str})",
        body_context={"body": "Attached are the latest recharge and sales reports."},
        attachments=attachments,
        recipients=recipients
    )