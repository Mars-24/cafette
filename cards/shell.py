from datetime import datetime, timedelta
from django.db import models
from django.utils.timezone import now
from django.utils.timezone import make_aware, get_current_timezone
import re
import logging
from django.core.files import File
import time
from django.db.models import Sum, F
from django.db.models import Q
from django.db.models.functions import Coalesce
import os
from django.conf import settings
from django.db import transaction
from django.db.models import Sum, Case, When, IntegerField, Value, F
from cards.services.finance_exporters import dict_to_csv_bytes, format_user, get_day_bounds, resolve_date
from organizations.models import EmployeeProfile, StudentProfile
from stores.models import Sale
from .models import CardAccount, CardDebit, CardPurchase, CardRecharge, CardTransaction
from .services.card_file_generator import generate_card_pdf
logger = logging.getLogger(__name__)


def bulk_link_cards():
    linked = 0
    skipped = 0

    with transaction.atomic():
        cards = CardAccount._base_manager.select_related("organization")

        employees = EmployeeProfile._base_manager.filter(
            card_account__isnull=True)
        students = StudentProfile._base_manager.filter(
            card_account__isnull=True)

        employee_lookup = {
            (e.organization_id, e.first_name.strip().lower(), e.last_name.strip().lower()): e
            for e in employees
        }

        student_lookup = {
            (s.organization_id, s.first_name.strip().lower(), s.last_name.strip().lower()): s
            for s in students
        }

        employees_to_update = []
        students_to_update = []

        for card in cards:
            first_name = (card.holder_first_name or "").strip().lower()
            last_name = (card.holder_last_name or "").strip().lower()
            key = (card.organization_id, first_name, last_name)

            if card.holder_type == "employee":
                profile = employee_lookup.get(key)

                if profile and not profile.card_account_id:
                    profile.card_account = card
                    employees_to_update.append(profile)
                    linked += 1
                else:
                    skipped += 1

            elif card.holder_type == "student":
                profile = student_lookup.get(key)

                if profile and not profile.card_account_id:
                    profile.card_account = card
                    students_to_update.append(profile)
                    linked += 1
                else:
                    skipped += 1

        EmployeeProfile._base_manager.bulk_update(
            employees_to_update, ["card_account"])
        StudentProfile._base_manager.bulk_update(
            students_to_update, ["card_account"])

    print(f"Linked: {linked}")
    print(f"Skipped: {skipped}")


def generate_missing_card_files():
    """
    Generates PDF files for cards missing a card_file
    or whose file is missing on disk.
    """

    cards = CardAccount._base_manager.all()

    generated = 0
    skipped = 0

    for card in cards:

        missing_db = not card.card_file

        missing_disk = False
        if card.card_file:
            path = os.path.join(settings.MEDIA_ROOT, card.card_file.name)
            missing_disk = not os.path.exists(path)

        if missing_db or missing_disk:

            try:
                pdf_file = generate_card_pdf(card)
                card.card_file.save(pdf_file.name, pdf_file, save=True)

                generated += 1
                print(f"Generated PDF for {card.card_number}")

            except Exception as e:
                print(f"Failed for {card.card_number}: {e}")

        else:
            skipped += 1

    print(f"\nDone.")
    print(f"Generated: {generated}")
    print(f"Skipped: {skipped}")


def rotate_qr_for_reprintable_cards():
    """
    Rotate QR codes for all CardAccounts that are deactivated.
    """
    # Filter all reprint cards
    eligible_cards = CardAccount._base_manager.filter(
        status=CardAccount.Status.REPRINT)

    # Keep track of how many were updated
    count = 0

    for card in eligible_cards:
        card.rotate_qr()
        count += 1

    print(f"Rotated QR codes for {count} reprint card(s).")


def generate_cards_for_qr_version(qr_version):
    """
    Generates PDF files for all cards that match a specific QR version.
    """
    # Filter cards by the requested QR version
    cards = CardAccount._base_manager.filter(qr_version=qr_version)

    if not cards.exists():
        print(f"No cards found for QR version {qr_version}")
        return

    for card in cards:
        try:
            pdf_file = generate_card_pdf(card)  # Your existing PDF generator
            card.card_file.save(pdf_file.name, pdf_file, save=True)
            print(f"Generated PDF for {card.card_number}")

        except Exception as e:
            print(f"Failed for {card.card_number}: {e}")

    print(f"\nDone generating cards for QR version {qr_version}.")


def generate_cards_for_rotated_date(target_date):
    """
    Generate PDFs for all cards rotated on a specific date.

    Args:
        target_date (datetime.date): The date to filter cards by.
    """

    # Ensure timezone awareness
    tz = get_current_timezone()

    # Start of the given day (00:00:00)
    start = make_aware(
        datetime.combine(target_date, datetime.min.time()),
        timezone=tz
    )

    # Start of the next day
    end = start + timedelta(days=1)

    # Query cards rotated within that day
    cards = CardAccount._base_manager.filter(
        qr_rotated_at__gte=start,
        qr_rotated_at__lt=end
    )

    if not cards.exists():
        print(f"No cards found rotated on {target_date}")
        return

    # Iterate safely for large datasets
    for card in cards.iterator(chunk_size=100):
        try:
            pdf_file = generate_card_pdf(card)
            card.card_file.save(pdf_file.name, pdf_file, save=True)
            print(f"Generated PDF for {card.card_number}")

        except Exception as e:
            print(f"Failed for {card.card_number}: {e}")

    print(f"\nDone generating cards rotated on {target_date}.")


def generate_cards_for_rotated_n_days_ago(n_days=0):
    """
    Generates PDF files for all cards whose qr_rotated_at
    happened exactly N days ago.
    """

    # Compute the day range
    target_day = now() - timedelta(days=n_days)

    start = target_day.replace(hour=0, minute=0, second=0, microsecond=0)
    end = start + timedelta(days=1)

    # Filter cards in that day range
    cards = CardAccount._base_manager.filter(
        qr_rotated_at__gte=start,
        qr_rotated_at__lt=end
    )

    if not cards.exists():
        print(f"No cards found rotated {n_days} day(s) ago")
        return

    for card in cards:
        try:
            pdf_file = generate_card_pdf(card)
            card.card_file.save(pdf_file.name, pdf_file, save=True)
            print(f"Generated PDF for {card.card_number}")

        except Exception as e:
            print(f"Failed for {card.card_number}: {e}")

    print(f"\nDone generating cards rotated {n_days} day(s) ago.")


def audit_card_balances(card_numbers=None):
    """
    Returns a dict of {account: computed_balance} for accounts
    where the stored balance differs from the computed transaction balance.
    If card_numbers is provided (a list), only those cards are audited.
    Prints details for each mismatch.
    """
    mismatches = {}

    # Fetch accounts depending on whether card_numbers is given
    if card_numbers is not None:
        accounts = CardAccount._base_manager.filter(
            card_number__in=card_numbers)
    else:
        accounts = CardAccount._base_manager.all()

    for account in accounts:

        credits = (
            CardTransaction._base_manager
            .filter(card_account=account, transaction_type="credit")
            .aggregate(Sum("amount"))["amount__sum"] or 0
        )

        debits = (
            CardTransaction._base_manager
            .filter(card_account=account, transaction_type="debit")
            .aggregate(Sum("amount"))["amount__sum"] or 0
        )

        computed_balance = credits - debits

        if account.balance != computed_balance:
            print(
                f"[AUDITED] {account.card_number} | stored={account.balance} | computed={computed_balance} | credits={credits}, debits={debits}"
            )
            mismatches[account] = computed_balance

    print(f"\n[AUDIT SUMMARY] Total mismatched accounts: {len(mismatches)}\n")
    return mismatches


def reconcile_card_balances(card_numbers=None):
    """
    Runs the audit first, then updates only accounts that failed the audit.
    Prints previous and rectified balances.
    Accepts an optional list of card_numbers to limit the audit scope.
    """
    mismatches = audit_card_balances(card_numbers=card_numbers)

    for account, computed_balance in mismatches.items():
        previous_balance = account.balance
        account.balance = computed_balance
        account.save(update_fields=["balance"])
        print(
            f"[RECONCILED] {account.card_number} | previous={previous_balance} → rectified={computed_balance}")

    print(f"\n[RECONCILIATION SUMMARY] Accounts corrected: {len(mismatches)}")


def get_recharges_queryset(card_numbers=None, completed_only=True):
    qs = CardRecharge._base_manager.all()

    if completed_only:
        qs = qs.filter(status="completed")

    if card_numbers:
        qs = qs.filter(card_account__card_number__in=card_numbers)

    return qs.select_related("card_account")


def find_recharges_without_transactions(card_numbers=None):
    missing = []
    total = 0

    recharges = get_recharges_queryset(card_numbers=card_numbers)

    for recharge in recharges:
        total += 1
        recharge_id_str = str(recharge.id)

        txn_exists = CardTransaction._base_manager.filter(
            Q(reference__icontains=recharge_id_str) |
            Q(description__icontains=recharge_id_str),
            card_account=recharge.card_account,
            transaction_type=CardTransaction.TransactionType.CREDIT
        ).exists()

        if not txn_exists:
            missing.append(recharge)

    print(f"\nChecked: {total}")
    print(f"Missing transactions: {len(missing)}\n")

    for r in missing:
        print(
            f"Recharge ID: {r.id} | "
            f"Amount: {r.amount} | "
            f"Card: {r.card_account.card_number} | "
            f"Status: {r.status}"
        )

    return missing


def normalize_recharge_transactions(card_numbers=None):
    created = 0
    updated = 0
    skipped = 0

    recharges = get_recharges_queryset(
        card_numbers=card_numbers,
        completed_only=True
    )

    for recharge in recharges:
        recharge_id_str = str(recharge.id)

        description = (
            f"Recharge via {recharge.payment_method}. "
            f"Recharge ID: {recharge.id}. "
            f"Card ID: {recharge.card_account.pk}"
        )

        txn = CardTransaction._base_manager.filter(
            Q(reference__icontains=recharge_id_str) |
            Q(description__icontains=recharge_id_str),
            card_account=recharge.card_account,
            transaction_type=CardTransaction.TransactionType.CREDIT
        ).first()

        with transaction.atomic():

            if txn:
                updated_fields = []

                if txn.reference != recharge_id_str:
                    txn.reference = recharge_id_str
                    updated_fields.append("reference")

                if txn.amount != recharge.amount:
                    txn.amount = recharge.amount
                    updated_fields.append("amount")

                if txn.card_account_id != recharge.card_account_id:
                    txn.card_account = recharge.card_account
                    updated_fields.append("card_account")

                if txn.description != description:
                    txn.description = description
                    updated_fields.append("description")

                if updated_fields:
                    txn.save(update_fields=updated_fields)
                    updated += 1
                    print(f"Updated transaction for recharge {recharge.id}")
                else:
                    skipped += 1

            else:
                CardTransaction.objects.create(
                    card_account=recharge.card_account,
                    transaction_type=CardTransaction.TransactionType.CREDIT,
                    amount=recharge.amount,
                    description=description,
                    reference=recharge_id_str,
                    created_by=recharge.created_by,
                )
                created += 1
                print(f"Created transaction for recharge {recharge.id}")

    print("\n--- SUMMARY ---")
    print(f"Created: {created}")
    print(f"Updated: {updated}")
    print(f"Skipped: {skipped}")


def normalize_cards_balances(card_numbers=None, dry_run=True):
    """
    Updates card balances to be:
        balance = total completed recharges - total debits - total sales
    
    Only updates accounts where stored balance differs from computed.
    """

    if card_numbers is not None:
        accounts = CardAccount._base_manager.filter(
            card_number__in=card_numbers
        )
    else:
        accounts = CardAccount._base_manager.all().order_by('card_number')

    updated_count = 0

    for account in accounts:
        # Sum completed recharges (money IN)
        total_recharges = (
            CardRecharge._base_manager
            .filter(
                card_account=account,
                status="completed",
                is_removed=False,
            )
            .aggregate(total=Sum("amount"))["total"]
            or 0
        )

        # Sum debits (money OUT — refunds, reversals, corrections)
        total_debits = (
            CardDebit._base_manager
            .filter(
                card_account=account,
                is_removed=False,
            )
            .aggregate(total=Sum("amount"))["total"]
            or 0
        )

        # Sum sales (money OUT — purchases)
        total_sales = (
            Sale._base_manager
            .filter(
                card_account=account,
                is_removed=False,
            )
            .aggregate(total=Sum("total_amount"))["total"]
            or 0
        )

        # Correct formula: IN - OUT
        calculated_balance = total_recharges - total_debits - total_sales

        if account.balance != calculated_balance:
            previous_balance = account.balance
            diff = calculated_balance - previous_balance

            if not dry_run:
                account.balance = calculated_balance
                account.save(update_fields=["balance"])

            updated_count += 1

            print(
                f"card: {account.card_number} | "
                f"recharges: +{total_recharges} | "
                f"debits: -{total_debits} | "
                f"sales: -{total_sales} | "
                f"calculated: {calculated_balance} | "
                f"stored: {previous_balance} | "
                f"diff: {diff:+d}"
            )

    print(f"\n[SUMMARY] Accounts with wrong balance: {updated_count}")
    return updated_count


def normalize_cards_balances_via_transactions(card_numbers=None, dry_run=True):
    """
    Balance = sum(CREDIT transactions) - sum(DEBIT transactions)
    Or directly: CardTransaction is source of truth.
    """
    
    if card_numbers is not None:
        accounts = CardAccount._base_manager.filter(card_number__in=card_numbers)
    else:
        accounts = CardAccount._base_manager.all().order_by("card_number")

    updated_count = 0

    for account in accounts:
        # Source of truth: CardTransaction
        totals = CardTransaction._base_manager.filter(
            card_account=account,
        ).aggregate(
            credits=Sum("amount", filter=models.Q(transaction_type="credit")),
            debits=Sum("amount", filter=models.Q(transaction_type="debit")),
        )
        
        total_credits = totals["credits"] or 0
        total_debits = totals["debits"] or 0
        calculated_balance = total_credits - total_debits

        if account.balance != calculated_balance:
            previous = account.balance
            diff = calculated_balance - previous

            if not dry_run:
                account.balance = calculated_balance
                account.save(update_fields=["balance"])

            updated_count += 1
            print(
                f"card: {account.card_number} | "
                f"credits: +{total_credits} | "
                f"debits: -{total_debits} | "
                f"calculated: {calculated_balance} | "
                f"stored: {previous} | "
                f"diff: {diff:+d}"
            )

    print(f"\n[SUMMARY] Wrong balances: {updated_count}")
    return updated_count


def delete_cardsnapshot_in_batches(batch_size=200, pause_seconds=1):
    """
    Delete all CardSnapshot objects and their historical records in batches.

    Parameters:
    - batch_size: number of objects to delete per batch
    - pause_seconds: seconds to wait between batches
    """
    from cards.models import CardSnapshot
    from cards.models import HistoricalCardSnapshot  # IMPORTANT

    total_deleted = 0

    while True:
        # Step 1: get batch of IDs only (lightweight)
        snapshot_ids = list(
            CardSnapshot._base_manager.values_list("id", flat=True)[
                :batch_size]
        )

        if not snapshot_ids:
            break

        # Step 2: bulk delete history
        HistoricalCardSnapshot.objects.filter(
            id__in=snapshot_ids   # ⚠️ may need adjustment (see below)
        ).delete()

        # Step 3: bulk delete snapshots
        deleted_count, _ = CardSnapshot._base_manager.filter(
            id__in=snapshot_ids
        ).delete()

        total_deleted += deleted_count
        print(f"Deleted batch: {deleted_count}, Total: {total_deleted}")

        time.sleep(pause_seconds)

    print(
        f"All CardSnapshot objects and historical records deleted. Total: {total_deleted}")


def generate_card_for_profile(profile):
    """
    Generates a CardAccount for a single StudentProfile or EmployeeProfile
    and links it to the profile. Returns the created CardAccount or None.
    """

    if not profile:
        return None

    # -----------------------------
    # Skip if profile already has a card
    # -----------------------------
    if getattr(profile, "card_account", None):
        logger.info(f"Profile {profile} already has a card, skipping.")
        return None

    org = getattr(profile, "organization", None)
    if not org:
        logger.error(f"Profile {profile} has no organization.")
        return None

    # Determine holder type and type code
    if isinstance(profile, StudentProfile):
        holder_type = CardAccount.HolderType.STUDENT
        type_code = "EL"
    elif isinstance(profile, EmployeeProfile):
        holder_type = CardAccount.HolderType.EMPLOYEE
        type_code = "PR"
    else:
        logger.error(f"Unknown profile type: {type(profile)}")
        return None

    with transaction.atomic():
        # -----------------------------
        # Get the last card for this org & type
        # -----------------------------
        last_card = (
            CardAccount.objects
            .select_for_update()
            .filter(
                organization=org,
                holder_type=holder_type,
                card_number__startswith=f"{org.card_prefix}{type_code}"
            )
            .order_by("-created_at")
            .first()
        )

        # -----------------------------
        # Compute next serial safely in Python
        # -----------------------------
        if last_card and last_card.card_number:
            prefix_len = len(org.card_prefix + type_code)
            try:
                serial = int(last_card.card_number[prefix_len:]) + 1
            except ValueError:
                serial = 1
        else:
            serial = 1

        card_number = f"{org.card_prefix}{type_code}{serial:05d}"

        # -----------------------------
        # Safety check to avoid duplicates
        # -----------------------------
        if CardAccount._base_manager.filter(card_number=card_number).exists():
            logger.warning(
                f"Card {card_number} already exists, skipping creation")
            return None

        # -----------------------------
        # Create card
        # -----------------------------
        card = CardAccount.objects.create(
            organization=org,
            holder_type=holder_type,
            holder_first_name=profile.first_name or "...",
            holder_last_name=profile.last_name or "...",
            holder_phone_number=profile.phone_number,
            status=CardAccount.Status.ACTIVE,
            is_active=True,
            card_number=card_number,
            user=getattr(profile, "user", None),
        )

        profile.card_account = card
        profile.save(update_fields=["card_account"])
        logger.info(f"Created card {card_number} for {profile}")

    # -----------------------------
    # Side effects outside transaction
    # -----------------------------
    try:
        card.ensure_qr()
    except Exception:
        logger.exception(f"QR generation failed for {card.card_number}")

    try:
        # Link existing PDF if present
        path = os.path.join(settings.MEDIA_ROOT,
                            "cards/card_files", f"{card.card_number}.pdf")
        if os.path.exists(path) and not card.card_file:
            with open(path, "rb") as f:
                card.card_file.save(
                    f"{card.card_number}.pdf", File(f), save=True)
            logger.info(f"Linked file for {card.card_number}")
    except Exception:
        logger.exception(f"File linking failed for {card.card_number}")

    return card


def add_version_to_card_files():
    """
    Rename card PDF files in MEDIA_ROOT/cards/card_files/ by appending _v1
    to any file that does not already have a _vXXX suffix.
    """
    folder = os.path.join(settings.MEDIA_ROOT, "cards", "card_files")
    version_pattern = re.compile(r"_v\d+\.pdf$")  # Matches _v{number}.pdf

    renamed_count = 0
    skipped_count = 0

    for filename in os.listdir(folder):
        if not filename.endswith(".pdf"):
            continue

        # Skip files that already have _vXXX
        if version_pattern.search(filename):
            skipped_count += 1
            continue

        old_path = os.path.join(folder, filename)
        name_part = filename.rsplit(".pdf", 1)[0]
        new_filename = f"{name_part}_v1.pdf"
        new_path = os.path.join(folder, new_filename)

        try:
            os.rename(old_path, new_path)
            renamed_count += 1
            print(f"Renamed {filename} → {new_filename}")
        except Exception as e:
            print(f"Failed to rename {filename}: {e}")

    print(f"Done: {renamed_count} renamed, {skipped_count} skipped")


def ensure_card_file(card, force_regenerate=False):
    """
    Ensures a card has the correct PDF file.

    - Uses versioned filename: card_{card_number}_v{qr_version}.pdf
    - Links existing file if present
    - Generates only if missing or forced
    """

    filename = f"card_{card.card_number}_v{card.qr_version}.pdf"
    file_path = os.path.join(
        settings.MEDIA_ROOT, "cards", "card_files", filename)

    # ✅ If already linked correctly and not forcing → skip
    if card.card_file and not force_regenerate:
        if card.card_file.name.endswith(filename):
            return "skipped"

    # ✅ If file exists on disk → just link it
    if os.path.exists(file_path) and not force_regenerate:
        try:
            with open(file_path, "rb") as f:
                card.card_file.save(filename, File(f), save=True)
            return "linked"
        except Exception:
            return "error"

    # ✅ Otherwise generate new PDF
    try:
        pdf_file = generate_card_pdf(card)
        card.card_file.save(filename, pdf_file, save=True)
        return "generated"
    except Exception:
        return "error"


def manually_validate_mobile_recharges(recharge_ids):
    if not recharge_ids:
        return 0

    with transaction.atomic():
        updated_count = (
            CardRecharge._base_manager
            .filter(id__in=recharge_ids)
            .exclude(status="completed")
            .update(status="completed")
        )

    print(f"✅ {updated_count} recharges marked as completed")
    return updated_count


def export_recharges_by_card(card_account_id):

    rows = []

    queryset = (
        CardRecharge._base_manager
        .filter(
            card_account_id=card_account_id,
            status="completed",
        )
        .select_related("created_by", "card_account")
    )

    for recharge in queryset.iterator(chunk_size=500):
        user = format_user(
            getattr(recharge.created_by, "first_name", ""),
            getattr(recharge.created_by, "last_name", ""),
            getattr(recharge.created_by, "email", "")
        )

        rows.append([
            recharge.created_at,
            # user,
            recharge.card_account.card_number,
            recharge.amount,
            recharge.payment_method,
            recharge.get_status_display(),
        ])

    return dict_to_csv_bytes(
        # ["created_at", "created_by", "card", "amount", "payment_method", "status"],
        ["date et heure", "n° de card", "montant", "method de paiement", "status"],
        rows
    )


def export_card_purchases_by_card(card_account_id):

    rows = []

    queryset = (
        CardPurchase._base_manager
        .filter(
            sale__card_account_id=card_account_id,
            sale__isnull=False,
        )
        .select_related(
            "sale",
            "sale__created_by",
            "sale__card_account",
            "sale__store"
        )
        .prefetch_related("sale__items__product_stock__product")
    )

    for purchase in queryset.iterator(chunk_size=500):
        sale = purchase.sale

        user = format_user(
            getattr(sale.created_by, "first_name", ""),
            getattr(sale.created_by, "last_name", ""),
            getattr(sale.created_by, "email", "")
        )

        items_summary = " | ".join(
            f"{item.product_stock.product.name} x{item.quantity} @ {item.unit_price:.2f} = {item.total_price:.2f}"
            for item in sale.items.all()
        )

        rows.append([
            sale.created_at,
            # user,
            sale.card_account.card_number,
            items_summary,
            sale.total_amount,
        ])

    return dict_to_csv_bytes(
        # ["created_at", "created_by", "card", "items", "total_amount"],
        ["date et heure", "n° de card", "articles", "montant total"],
        rows
    )


def verify_fedapay_transactions_shell(txn_month=None):
    from .utils import verify_fedapay_txn
    from base.utils import current_month

    if not txn_month:
        txn_month = current_month

    verifiable_recharges = CardRecharge._base_manager.filter(
        created_at__gte=txn_month,
        payment_method='mobile',
    ).exclude(
        status__in=["completed", "expired", "cancelled"]
    ).values("id", "reference")

    checked = 0
    errors = 0

    print("\n=== START: Batch Verify Transactions ===\n")

    for recharge in verifiable_recharges:

        if not recharge.reference:

            print(
                f"⚠️ Skipping ID={recharge.id}: no reference"
            )
            continue

        try:

            print(
                f"Checking ID={recharge.id} "
                f"REF={recharge.reference}"
            )

            result = verify_fedapay_txn(recharge.reference)

            checked += 1

            if result:

                print(
                    f"→ STATUS: "
                    f"{result.get('fedapay_status')}"
                )

            else:
                print("→ No result returned")

        except Exception as e:

            errors += 1

            print(
                f"[ERROR] "
                f"ID={recharge.id} "
                f"REF={recharge.reference}: "
                f"{str(e)}"
            )

    print("\n=== DONE ===")
    print(f"Checked: {checked}")
    print(f"Errors: {errors}\n")

    return {
        "checked": checked,
        "errors": errors,
    }
