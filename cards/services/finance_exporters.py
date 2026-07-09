import csv
from io import StringIO
from datetime import datetime, time
from collections import defaultdict

from django.utils import timezone
from django.db.models import Sum, DecimalField, Value
from django.db.models.functions import Coalesce

from cards.models import CardRecharge, CardAccount, CardSnapshot, CardTransaction
from stores.models import Sale
from organizations.models import Organization


# =========================
# UTILS
# =========================
def format_user(first, last, email):
    full_name = f"{first or ''} {last or ''}".strip()
    return full_name if full_name else email or ""

def resolve_date(date=None):
    if date is None:
        return timezone.localdate()
    if isinstance(date, str):
        return datetime.strptime(date, "%Y-%m-%d").date()
    return date

def get_day_bounds(target_date):
    start = timezone.make_aware(datetime.combine(target_date, time.min))
    end = timezone.make_aware(datetime.combine(target_date, time.max))
    if target_date == timezone.localdate():
        end = timezone.now()
    return start, end

def dict_to_csv_bytes(headers, rows):
    output = StringIO()
    writer = csv.writer(output)
    writer.writerow(headers)
    writer.writerows(rows)
    return output.getvalue().encode("utf-8")


# =========================
# RECHARGES (FIXED)
# =========================
def export_recharges_by_org(date=None):
    target_date = resolve_date(date)
    start, end = get_day_bounds(target_date)

    rows_by_org = defaultdict(list)

    # include organization id & name for keying
    queryset = CardRecharge.objects.filter(
        status="completed",
        created_at__range=(start, end)
    ).select_related("created_by", "card_account__organization")

    for recharge in queryset.iterator(chunk_size=500):
        org = recharge.card_account.organization
        key = f"{org.card_prefix}_data"

        user = format_user(
            getattr(recharge.created_by, "first_name", ""),
            getattr(recharge.created_by, "last_name", ""),
            getattr(recharge.created_by, "email", "")
        )

        rows_by_org[key].append([
            recharge.created_at,
            user,
            recharge.card_account.card_number,
            recharge.amount,
            recharge.payment_method,
            recharge.get_status_display(),
        ])

    return {
        org: dict_to_csv_bytes(
            ["created_at", "created_by", "card", "amount", "payment_method", "status"],
            rows
        )
        for org, rows in rows_by_org.items()
    }


# =========================
# SALES (UNCHANGED)
# =========================
def export_sales_by_org(date=None):
    target_date = resolve_date(date)
    start, end = get_day_bounds(target_date)

    rows_by_org = defaultdict(list)

    queryset = (
        Sale.objects.filter(created_at__range=(start, end))
        .select_related("created_by", "card_account__organization")
        .prefetch_related("items__product_stock__product")
    )

    for sale in queryset.iterator(chunk_size=500):
        org = sale.card_account.organization
        key = f"{org.card_prefix}_data"

        user = format_user(
            getattr(sale.created_by, "first_name", ""),
            getattr(sale.created_by, "last_name", ""),
            getattr(sale.created_by, "email", "")
        )

        items_summary = " | ".join(
            f"{item.product_stock.product.name} x{item.quantity} @ {item.unit_price:.2f} = {item.total_price:.2f}"
            for item in sale.items.all()
        )

        rows_by_org[key].append([
            sale.created_at,
            user,
            sale.card_account.card_number,
            items_summary,
            sale.total_amount,
        ])

    return {
        org: dict_to_csv_bytes(
            ["created_at", "created_by", "card", "items", "total_amount"],
            rows
        )
        for org, rows in rows_by_org.items()
    }


# =========================
# TRANSACTIONS (FIXED)
# =========================
def export_card_transactions_by_org(date=None):
    target_date = resolve_date(date)
    start, end = get_day_bounds(target_date)

    rows_by_org = defaultdict(list)

    queryset = CardTransaction.objects.filter(
        created_at__range=(start, end)
    ).select_related("created_by", "card_account__organization")

    for tx in queryset.iterator(chunk_size=500):
        org = tx.card_account.organization
        key = f"{org.card_prefix}_data"

        user = format_user(
            getattr(tx.created_by, "first_name", ""),
            getattr(tx.created_by, "last_name", ""),
            getattr(tx.created_by, "email", "")
        )

        rows_by_org[key].append([
            tx.created_at,
            user,
            tx.card_account.card_number,
            tx.amount,
            tx.transaction_type,
        ])

    return {
        org: dict_to_csv_bytes(
            ["created_at", "created_by", "card", "amount", "transaction_type"],
            rows
        )
        for org, rows in rows_by_org.items()
    }


# =========================
# SNAPSHOTS (UNCHANGED)
# =========================
def export_card_snapshots_by_org(date=None):
    target_date = resolve_date(date)

    snapshot_time = timezone.now().replace(minute=0, second=0, microsecond=0)
    if date:
        snapshot_time = snapshot_time.replace(
            year=target_date.year,
            month=target_date.month,
            day=target_date.day,
        )

    rows_by_org = defaultdict(list)

    recharge_totals = {
        r["card_account_id"]: r["total"]
        for r in CardRecharge.objects.filter(created_at__lte=snapshot_time)
        .values("card_account_id")
        .annotate(total=Coalesce(Sum("amount"), Value(0), output_field=DecimalField()))
    }

    sale_totals = {
        s["card_account_id"]: s["total"]
        for s in Sale.objects.filter(created_at__lte=snapshot_time)
        .values("card_account_id")
        .annotate(total=Coalesce(Sum("total_amount"), Value(0), output_field=DecimalField()))
    }

    snapshots_to_create = []

    accounts = CardAccount.objects.values_list(
        "id",
        "organization_id",
        "organization__name",
        "card_number",
    )
    for acc_id, org_id, org_name, card_number in accounts.iterator(chunk_size=2000):
        credits = recharge_totals.get(acc_id, 0)
        debits = sale_totals.get(acc_id, 0)
        balance = credits - debits

        snapshots_to_create.append(
            CardSnapshot(
                card_account_id=acc_id,
                organization_id=org_id,
                timestamp=snapshot_time,
                credits=credits,
                debits=debits,
                balance=balance,
            )
        )

        key = f"{org_id}_{org_name}"
        rows_by_org[key].append([snapshot_time, card_number, credits, debits, balance])

    CardSnapshot.objects.bulk_create(snapshots_to_create, ignore_conflicts=True, batch_size=1000)

    return {
        org: dict_to_csv_bytes(
            ["timestamp", "card_number", "credits", "debits", "balance"],
            rows
        )
        for org, rows in rows_by_org.items()
    }


# =========================
# CARD ACCOUNTS (FIXED)
# =========================
def export_card_accounts_by_org():
    rows_by_org = defaultdict(list)

    queryset = CardAccount.objects.select_related("organization", "user").all()

    for card in queryset:
        org = card.organization
        key = f"{org.card_prefix}_data"

        full_name = card.full_name
        holder_type = card.get_holder_type_display()
        status = card.get_status_display()

        rows_by_org[key].append([
            card.card_number,
            holder_type,
            full_name,
            card.balance,
            status,
        ])

    return {
        org: dict_to_csv_bytes(
            ["card_number", "holder_type", "full_name", "balance", "status"],
            rows
        )
        for org, rows in rows_by_org.items()
    }
