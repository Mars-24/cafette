from django.db.models import Max
from django.utils.timezone import now
import pytz
import requests
from accounts.models import CustomUser  # adjust import if needed
from cards.models import CardRecharge, CardAccount
from datetime import datetime
import os
import datetime
from django.core.files import File
from django.conf import settings
from django.db import transaction
from django.apps import apps
from django.utils.dateparse import parse_datetime
from cards.services.card_file_generator import generate_card_pdf
from utils import get_clean_csv_reader
from .models import CardAccount, CardPurchase, CardPurchaseItem, CardSnapshot, CardTransaction
from django.utils import timezone
import logging
logger = logging.getLogger(__name__)


FEDAPAY_STATUS_MAP = {
    # SUCCESS
    "approved": "completed",
    "transferred": "completed",

    # PENDING
    "created": "pending",

    # FAILURE
    "declined": "failed",

    # EXPIRED
    "expired": "expired",

    # CANCELLED
    "canceled": "cancelled",

    # REMOVED
    "deleted": "deleted",

    # REFUND
    "refunded": "refunded",
}

@transaction.atomic
def import_card_accounts_from_csv(file, organization):

    EmployeeProfile = apps.get_model("organizations", "EmployeeProfile")
    StudentProfile = apps.get_model("organizations", "StudentProfile")

    created_count = 0

    for i, row in enumerate(get_clean_csv_reader(file), start=1):
        print(row)
        card_number = row.get("card_number")
        first_name = row.get("holder_first_name")
        last_name = row.get("holder_last_name")
        qr_hash = row.get("qr_hash")

        if not card_number:
            print(f"Row {i} skipped: missing card_number")
            continue

        # Parse nullable datetime fields
        def parse_dt(value):
            return parse_datetime(value) if value else None

        # Parse balance safely
        try:
            balance = int(row.get("balance") or 0)
        except ValueError:
            balance = 0

        holder_type = (row.get("holder_type") or "other").lower()
        status = row.get("status") or CardAccount.Status.UNASSIGNED

        # Create CardAccount
        card = CardAccount.objects.create(
            organization=organization,
            card_number=card_number,
            holder_first_name=first_name,
            holder_last_name=last_name,
            holder_phone_number=row.get("holder_phone_number") or None,
            holder_type=holder_type,
            status=status,
            qr_hash=qr_hash,
            qr_version=int(row.get("qr_version") or 1),
            qr_rotated_at=parse_dt(row.get("qr_rotated_at")),
            deactivated_at=parse_dt(row.get("deactivated_at")),
            deactivation_reason=row.get("deactivation_reason") or None,
            balance=balance,
            # If storing file path or URL, else handle differently
            card_file=row.get("card_file") or None,
        )

        user_email = row.get("user_email")

        # Link existing profiles by email instead of ID (adjust based on your actual lookup field)
        if holder_type == "employee" and user_email:
            employee = EmployeeProfile.objects.filter(
                organization=organization,
                first_name__iexact=first_name.strip() if first_name else "",
                last_name__iexact=last_name.strip() if last_name else "",
            ).first()

            if employee and not employee.card_account:
                employee.card_account = card
                employee.save(update_fields=["card_account"])
            else:
                print(f"Row {i}: Employee profile not found or already linked")

        elif holder_type == "student" and user_email:
            student = StudentProfile.objects.filter(
                organization=organization,
                first_name__iexact=first_name.strip() if first_name else "",
                last_name__iexact=last_name.strip() if last_name else "",
            ).first()

            if student and not student.card_account:
                student.card_account = card
                student.save(update_fields=["card_account"])
            else:
                print(f"Row {i}: Student profile not found or already linked")

        created_count += 1

    print(f"Imported {created_count} card accounts")
    return created_count


@transaction.atomic
def finalize_sale(sale):
    """
    Creates the CardPurchase, CardPurchaseItems and CardTransaction
    once a Sale is finalized.
    """

    if sale.total_amount <= 0:
        raise ValueError("Cannot finalize a sale with zero total.")

    # Prevent duplicate purchases
    purchase, created = CardPurchase.objects.get_or_create(
        sale=sale,
        defaults={
            "notes": f"Auto-generated from Sale #{sale.id}"
        }
    )

    if created:
        # Link SaleItems to CardPurchaseItems
        for item in sale.items.all():
            CardPurchaseItem.objects.create(
                purchase=purchase,
                sale_item=item
            )

        # Create transaction
        CardTransaction.objects.create(
            card_account=sale.card_account,
            transaction_type=CardTransaction.TransactionType.DEBIT,
            amount=sale.total_amount,
            reference=f"Sale #{sale.id}"
        )


@transaction.atomic
def sync_sale_transaction(sale):
    """
    Syncs the CardTransaction amount if the Sale total changes.
    """

    try:
        purchase = sale.card_purchase
    except CardPurchase.DoesNotExist:
        return

    transaction = CardTransaction.objects.get(
        card_account=sale.card_account,
        reference=f"Sale #{sale.id}"
    )

    if transaction.amount != sale.total_amount:
        transaction.amount = sale.total_amount
        transaction.save(update_fields=["amount"])


def link_card_files():

    base_path = os.path.join(settings.MEDIA_ROOT, "cards", "card_files")

    for card_account in CardAccount._base_manager.all():

        card_file_name = f"card_{card_account.card_number}.pdf"
        card_file_path = os.path.join(base_path, card_file_name)

        if os.path.exists(card_file_path):

            with open(card_file_path, "rb") as file:
                card_account.card_file.save(
                    card_file_name, File(file), save=True)

            print(f"Linked card file for {card_account.card_number}")

        else:
            print(f"Card file not found for {card_account.card_number}")


def import_card_recharges_from_csv(file, organization):
    created_count = 0

    for row in get_clean_csv_reader(file):

        # Skip empty rows
        if not any([
            row.get("card_number"),
            row.get("amount"),
        ]):
            continue

        try:
            card_account = CardAccount.objects.get(
                card_number=row.get("card_number"),
                organization=organization
            )
        except CardAccount.DoesNotExist:
            print(f"Card not found: {row.get('card_number')}")
            continue

        # ----------------------------
        # Parse created_at datetime (timezone-aware)
        # ----------------------------
        created_at_str = row.get("created_at")
        if created_at_str:
            # Remove hidden/unprintable characters
            clean_str = "".join(
                c for c in created_at_str if c.isdigit() or c in "/: ")
            try:
                naive_dt = datetime.strptime(clean_str, "%d/%m/%Y %H:%M")
                tz = pytz.timezone(settings.TIME_ZONE)
                created_at = tz.localize(naive_dt)
            except Exception as e:
                print(
                    f"Invalid date after cleaning: {repr(clean_str)}, using now(). Error: {e}")
                created_at = timezone.now()

        print(f"Creatred at: {created_at}")
        # ----------------------------
        # Resolve creator from email
        # ----------------------------
        creator = None
        created_by_email = row.get("created_by")

        if created_by_email:
            try:
                creator = CustomUser.objects.get(
                    email=created_by_email.strip())
            except CustomUser.DoesNotExist:
                print(f"User not found: {created_by_email}")

        # ----------------------------
        # Create recharge
        # ----------------------------
        recharge = CardRecharge.objects.create(
            card_account=card_account,
            amount=int(row.get("amount")),
            payment_method=row.get("payment_method") or "cash",
            reference=row.get("reference") or None,
            status=row.get("status") or "completed",
            created_by=creator,
            created_at=created_at,          # now works correctly
            payment_datetime=created_at,    # optional: same as created_at
        )

        created_count += 1

    return created_count


def prune_old_snapshots():
    cutoff_date = now().date().replace(day=1)  # beginning of current month
    old_snapshots = CardSnapshot.objects.filter(timestamp__lt=cutoff_date)

    # Keep only the last snapshot per card per day
    keep_ids = old_snapshots.values('card_account', 'timestamp__date').annotate(
        last_id=Max('id')
    ).values_list('last_id', flat=True)

    # Delete all other old snapshots
    old_snapshots.exclude(id__in=keep_ids).delete()


from collections import namedtuple
import logging
import requests
from django.conf import settings
from django.db import transaction

logger = logging.getLogger(__name__)


def check_recharge(data):
    """
    Check a single recharge against FedaPay API.
    Accepts either a dict, a namedtuple Row, or a CardRecharge model instance.
    """
    # Handle different input types
    if hasattr(data, "reference"):
        # namedtuple Row or model instance: use attribute access
        reference = data.reference
        recharge_id = getattr(data, "id", None)
    elif isinstance(data, dict):
        reference = data["reference"]
        recharge_id = data.get("id")
    else:
        # Fallback: try dict-style then attribute-style
        try:
            reference = data["reference"]
            recharge_id = data.get("id")
        except (TypeError, AttributeError):
            reference = data.reference
            recharge_id = getattr(data, "id", None)

    try:
        result = verify_fedapay_txn(reference)

        if not result:
            return None

        return {
            "id": recharge_id,
            "reference": reference,
            "fedapay_status": result.get("fedapay_status"),
            "old_status": result.get("old_status"),
            "new_status": result.get("local_status"),
        }

    except Exception as e:
        logger.error(
            "verify_fedapay_txn failed for %s: %s",
            reference,
            e,
            exc_info=True,
        )
        return None


def verify_fedapay_txn(transaction_id):
    """
    Verify a transaction with FedaPay API and update local status.
    Returns verification result dict. Does NOT save if called from bulk
    (to avoid threading issues), but current implementation saves directly.
    """

    recharge = CardRecharge._base_manager.filter(
        reference=transaction_id
    ).first()

    if not recharge:
        print(f"[FEDAPAY ERROR] Recharge not found for {transaction_id}")
        return {
            "reference": transaction_id,
            "fedapay_status": None,
            "local_status": None,
            "old_status": None,
            "error": "recharge_not_found",
        }

    # Ensure _old_status exists for signals/custom save()
    if not hasattr(recharge, '_old_status'):
        recharge._old_status = recharge.status

    headers = {
        "Authorization": f"Bearer {settings.FEDAPAY_API_KEY}",
        "Accept": "application/json",
    }

    try:
        url = f"{settings.FEDAPAY_API_URL}/transactions/{transaction_id}"
        response = requests.get(url, headers=headers, timeout=15)
        response.raise_for_status()

        data = response.json()
        tx = data.get("v1/transaction")

        if not tx:
            transactions = data.get("v1/transactions")
            if transactions and isinstance(transactions, list):
                tx = transactions[0]

        if not tx:
            raise ValueError("No transaction returned from FedaPay")

        fedapay_status = tx.get("status")
        print('fedapay_status : ', fedapay_status)

        if not fedapay_status:
            raise ValueError("Missing transaction status")

        fedapay_status = fedapay_status.lower().strip()
        local_status = FEDAPAY_STATUS_MAP.get(fedapay_status, fedapay_status)
        old_status = recharge.status

        # Only save if status actually changed
        if old_status != local_status:
            with transaction.atomic():
                recharge.status = local_status
                recharge.save(update_fields=["status"])

            print(f"[STATUS UPDATED] {transaction_id}: {old_status} -> {local_status}")

        print("\n==============================")
        print("TRANSACTION ID:", transaction_id)
        print("FEDAPAY STATUS:", fedapay_status)
        print("CAFETE STATUS:", local_status)
        print("==============================\n")

        return {
            "reference": transaction_id,
            "fedapay_status": fedapay_status,
            "local_status": local_status,
            "old_status": old_status,
        }

    except Exception as e:
        print(f"[FEDAPAY ERROR] {transaction_id} -> {str(e)}")
        logger.exception("Fedapay verification failed for %s", transaction_id)
        return {
            "reference": transaction_id,
            "fedapay_status": None,
            "local_status": None,
            "old_status": recharge.status if recharge else None,
            "error": str(e),
        }
        

def is_allowed_run_time():
    now = timezone.localtime()

    # Monday=0 ... Sunday=6
    is_weekday = now.weekday() < 5

    is_work_hours = 7 <= now.hour < 23  # 7am–11pm

    return is_weekday and is_work_hours


def rotate_qr_and_regenerate_file_for_reprintable_cards():

    eligible_cards = CardAccount._base_manager.filter(
        status=CardAccount.Status.REPRINT
    )

    processed_cards = []

    for card in eligible_cards:

        try:
            print(f"\nPROCESSING CARD: {card.id}")

            # rotate qr
            card.rotate_qr()

            print("QR ROTATED")

            # generate pdf
            pdf_file = generate_card_pdf(card)

            print("PDF GENERATED:", pdf_file)

            # save file
            card.card_file.save(
                pdf_file.name,
                pdf_file,
                save=True
            )

            print("FILE SAVED:", card.card_file.name)

            processed_cards.append(card)

        except Exception as e:
            print(f"\nFAILED CARD {card.id}")
            print(e)

    print("processed_cards:", processed_cards)

    return processed_cards
