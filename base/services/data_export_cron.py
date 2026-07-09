import os
import re
import zipfile
import shutil
import logging
from pathlib import Path
from django.conf import settings
from django.utils import timezone
from django.core.mail import EmailMessage
from django.http import FileResponse, JsonResponse
from django.core.cache import cache

logger = logging.getLogger(__name__)

from cards.services.finance_exporters import (
    export_card_accounts_by_org,
    export_sales_by_org,
    export_recharges_by_org,
    export_card_snapshots_by_org,
)

# =========================
# CONFIG
# =========================
MAX_SIZE = 20 * 1024 * 1024  # 20MB


# =========================
# HELPERS
# =========================
def safe_name(name: str) -> str:
    return re.sub(r"[^a-zA-Z0-9_-]", "_", name.strip())


# =========================
# ZIP EXPORT (OPTIMIZED)
# =========================
def export_all_to_zip(date=None):
    logger.info("Export starting")

    now = timezone.localtime()
    timestamp = now.strftime("%Y-%m-%d_%H-%M-%S")

    base_dir = Path(settings.MEDIA_ROOT) / "exports" / timestamp
    base_dir.mkdir(parents=True, exist_ok=True)

    zip_paths = []
    zip_index = 1
    current_size = 0

    def create_new_zip():
        nonlocal zip_index, current_size

        zip_path = base_dir / f"exports_part{zip_index}.zip"
        zip_file = zipfile.ZipFile(
            zip_path, "w", compression=zipfile.ZIP_DEFLATED
        )

        zip_paths.append(zip_path)
        current_size = 0
        return zip_file

    zip_file = create_new_zip()

    def add_bytes(csv_bytes, arcname):
        nonlocal zip_file, zip_index, current_size

        file_size = len(csv_bytes)

        # skip files too large
        if file_size > MAX_SIZE:
            logger.warning("Skipping large file: %s", arcname)
            return

        # split zip if needed
        if current_size + file_size > MAX_SIZE:
            zip_file.close()
            zip_index += 1
            zip_file = create_new_zip()

        zip_file.writestr(arcname, csv_bytes)
        current_size += file_size

    def write_grouped_files(data_dict, filename):
        logger.info("Processing %s", filename)

        for org_key, csv_bytes in data_dict.items():
            org_safe = safe_name(org_key)
            file_name = f"{filename}_{timestamp}.csv"
            arcname = f"{org_safe}/{file_name}"

            add_bytes(csv_bytes, arcname)

    # 🔥 RUN EXPORTS
    write_grouped_files(export_recharges_by_org(date), "recharges")
    write_grouped_files(export_sales_by_org(date), "sales")
    write_grouped_files(export_card_accounts_by_org(), "card_accounts")

    zip_file.close()

    logger.info("Generated %s ZIP(s)", len(zip_paths))
    return zip_paths, base_dir


def export_finances_as_zip(date=None):
    logger.info("Finance export starting")

    now = timezone.localtime()
    timestamp = now.strftime("%Y-%m-%d_%H-%M-%S")

    base_dir = Path(settings.MEDIA_ROOT) / "exports" / timestamp
    base_dir.mkdir(parents=True, exist_ok=True)

    zip_paths = []
    zip_index = 1
    current_size = 0

    def create_new_zip():
        nonlocal zip_index, current_size

        zip_path = base_dir / f"exports_part{zip_index}.zip"
        zip_file = zipfile.ZipFile(
            zip_path, "w", compression=zipfile.ZIP_DEFLATED
        )

        zip_paths.append(zip_path)
        current_size = 0
        return zip_file

    zip_file = create_new_zip()

    def add_bytes(csv_bytes, arcname):
        nonlocal zip_file, zip_index, current_size

        file_size = len(csv_bytes)

        if file_size > MAX_SIZE:
            logger.warning("Skipping large file: %s", arcname)
            return

        if current_size + file_size > MAX_SIZE:
            zip_file.close()
            zip_index += 1
            zip_file = create_new_zip()

        zip_file.writestr(arcname, csv_bytes)
        current_size += file_size

    # 🔥 STEP 1: GET ALL DATA
    recharges = export_recharges_by_org(date)
    sales = export_sales_by_org(date)
    snapshots = export_card_snapshots_by_org(date)

    # 🔥 STEP 2: COLLECT ALL ORG KEYS
    all_orgs = set(recharges) | set(sales) | set(snapshots)

    # 🔥 STEP 3: WRITE PER ORG (THIS FIXES YOUR ISSUE)
    for org_key in all_orgs:
        org_safe = safe_name(org_key)

        if org_key in recharges:
            arcname = f"{org_safe}/recharges_{timestamp}.csv"
            add_bytes(recharges[org_key], arcname)

        if org_key in sales:
            arcname = f"{org_safe}/sales_{timestamp}.csv"
            add_bytes(sales[org_key], arcname)

        if org_key in snapshots:
            arcname = f"{org_safe}/card_snapshots_{timestamp}.csv"
            add_bytes(snapshots[org_key], arcname)

    zip_file.close()

    logger.info("Generated %s ZIP(s)", len(zip_paths))
    return zip_paths, base_dir


# =========================
# FILE SPLITTING (EMAIL SAFE)
# =========================
def split_file(file_path, chunk_size=25 * 1024 * 1024):
    chunks = []

    file_size = os.path.getsize(file_path)
    if file_size <= chunk_size:
        return [file_path]

    with open(file_path, "rb") as f:
        i = 0
        while True:
            chunk = f.read(chunk_size)
            if not chunk:
                break

            chunk_path = f"{file_path}.part{i+1}"
            with open(chunk_path, "wb") as chunk_file:
                chunk_file.write(chunk)

            chunks.append(chunk_path)
            i += 1

    return chunks


# =========================
# EMAIL SENDER
# =========================
def send_files_via_email(subject, body, recipients, file_paths, from_email=None):
    if from_email is None:
        from_email = getattr(settings, "DEFAULT_FROM_EMAIL", "noreply@example.com")

    email = EmailMessage(
        subject=subject,
        body=body,
        from_email=from_email,
        to=recipients,
    )

    for file_path in file_paths:
        email.attach_file(file_path)

    email.send()
    logger.info("Email sent")


# =========================
# MAIN PROCESS (EXPORT + EMAIL)
# =========================
def export_and_email_data(date=None):
    lock_key = f"exports:email:lock:{date or 'latest'}"
    if not cache.add(lock_key, "1", timeout=60 * 30):
        logger.info("Export already running")
        return
    now = timezone.localtime()
    formatted_time = now.strftime("%d/%m/%Y %H:%M:%S")

    zip_paths = []
    all_files_to_send = []
    base_dir = None

    try:
        zip_paths, base_dir = export_all_to_zip(date)

        # split if needed
        for zip_path in zip_paths:
            split_paths = split_file(zip_path)
            all_files_to_send.extend(split_paths)

        message = f"""
            Export des données

            Bonjour,

            Veuillez trouver en pièce jointe l’export des données.

            Généré à : {formatted_time}

            Cordialement,
            Votre système
            """

        # send one file per email
        for file_path in all_files_to_send:
            send_files_via_email(
                subject=f"Export - {formatted_time}",
                body=message,
                recipients=[
                    "joeyanyim@gmail.com",
                    "escaleafricaine@gmail.com",
                ],
                file_paths=[file_path],
            )

    except Exception as e:
        logger.error("Export failed: %s", e)

    finally:
        # cleanup zip folder
        if base_dir and base_dir.exists():
            shutil.rmtree(base_dir)
            logger.info("Temp folder deleted")

        # cleanup split files
        for file_path in all_files_to_send:
            if os.path.exists(file_path):
                os.remove(file_path)

        cache.delete(lock_key)
        logger.info("Process complete")


