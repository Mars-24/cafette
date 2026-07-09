from cards.models import CardAccount
import os
from django.conf import settings
from cards.shell import generate_card_for_profile
from organizations.services.credentials_generator import generate_cardholder_invitation_pdf, generate_password, get_next_parent_serial, generate_parent_invitation_pdf
from accounts.models import UserOrganizationRole
from organizations.utils import create_parent_access
from .models import (
    EmployeeAccountCredential,
    EmployeeProfile,
    ParentProfile,
    CustomUser,
    ParentAccountCredential,
    StudentAccountCredential,
)
from django.db import transaction
from .models import StudentProfile, ParentProfile, Family, Organization
from utils import *


def sync_families_shell(organization):
    created_families = 0

    students = StudentProfile._base_manager.filter(
        organization=organization,
        parent_email_list__isnull=False
    ).exclude(parent_email_list="")

    parents = ParentProfile._base_manager.filter(
        organization=organization,
        email__isnull=False
    )

    with transaction.atomic():
        for student in students:
            email_list = [
                e.strip().lower()
                for e in student.parent_email_list.split(",")
                if e.strip()
            ]

            if not email_list:
                continue

            matched_parents = parents.filter(email__in=email_list)

            if not matched_parents.exists():
                print(f"No parents found for student {student}")
                continue

            matched_parent_ids = set(
                matched_parents.values_list('id', flat=True)
            )

            # 🔹 Find existing family
            family = None
            for f in Family._base_manager.filter(organization=organization).prefetch_related('parents'):
                family_parent_ids = set(f.parents.values_list('id', flat=True))
                if family_parent_ids == matched_parent_ids:
                    family = f
                    break

            # 🔹 Create if not found
            if not family:
                family_name = f"Famille - {student.last_name}"[:128]
                family = Family.objects.create(
                    organization=organization,
                    name=family_name,
                )
                created_families += 1
                print(f"✅ Created family: {family_name}")

            # 🔹 Link parents & student
            family.parents.add(*matched_parents)
            family.students.add(student)

            # 🔹 Sync card accounts
            if student.card_account:
                for parent in matched_parents:
                    if not parent.card_accounts.filter(id=student.card_account.id).exists():
                        parent.card_accounts.add(student.card_account)
                        print(
                            f"   🔹 Linked {student.full_name()} card to parent {parent.full_name}")

    print(f"\n🎉 Done. {created_families} families created.")


def sync_all_family_card_accounts(organization=None):

    families = Family._base_manager.all()

    if organization:
        families = families.filter(organization=organization)
        print(f"Filtering by organization: {organization}")
    else:
        print("Running for ALL families")

    families = families.prefetch_related(
        'students__card_account',
        'parents__card_accounts'
    )

    total_families = families.count()
    print(f"Total families to process: {total_families}\n")

    total_links_added = 0

    for i, family in enumerate(families, start=1):
        print(f"\nProcessing Family #{i}: {family.name}")

        students = family.students.all()
        parents = family.parents.all()

        print(f"Students: {students.count()} | Parents: {parents.count()}")

        card_accounts = {
            student.card_account
            for student in students
            if student.card_account
        }

        if not card_accounts:
            print("⚠️ No card accounts found for students. Skipping.")
            continue

        print(f"Found {len(card_accounts)} card accounts")

        for parent in parents:
            existing_ids = {ca.id for ca in parent.card_accounts.all()}

            new_cards = [c for c in card_accounts if c.id not in existing_ids]

            if new_cards:
                parent.card_accounts.add(*new_cards)
                total_links_added += len(new_cards)

                print(
                    f"✅ Parent {parent.id}: Added {len(new_cards)} new card(s)"
                )

    print("\nSync complete!")
    print(f"Total new card links added: {total_links_added}\n")


def create_parent_accounts_shell(org, limit=0):
    """
    Create parent accounts for parents without a user account.
    org: Organization instance
    limit: max number of parents to create at once
    """

    parents = (
        ParentProfile._base_manager
        .filter(
            organization=org,
            user__isnull=True,
            email__isnull=False,
        )[:limit]
        .select_related("organization")
    )

    if not parents.exists():
        print("All parents already have accounts.")
        return 0

    total_created = 0

    with transaction.atomic():

        start_serial = get_next_parent_serial(org)
        serial = start_serial

        for parent in parents:

            # Generate identifiers
            identifier = f"{org.card_prefix}PA{serial:05d}"
            number_part = f"{serial:04d}"
            serial += 1

            last_name_word = (parent.last_name or "parent").split()[0].lower()
            username = f"{last_name_word}_{number_part}"

            # Generate password
            password = generate_password()

            # Create the user
            user = CustomUser.objects.create_user(
                unique_identifier=identifier,
                username=username,
                first_name=parent.first_name or "",
                last_name=parent.last_name or "",
                password=password,
                is_active=True
            )

            # Create UserOrganizationRole
            org_role, created = UserOrganizationRole.objects.get_or_create(
                user=user,
                organization=org,
                defaults={"role": UserOrganizationRole.Role.PARENT},
            )

            # Assign current organization & role to profile
            user.profile.current_organization = org
            user.profile.current_organization_role = org_role
            user.profile.save()

            # Create ParentAccountCredential
            ParentAccountCredential.objects.create(
                parent=parent,
                user=user,
                organization=org,
                identifier=identifier,
                password=password
            )

            # Link parent to user
            parent.user = user
            parent.save(update_fields=["user"])

            # Generate invitation PDF
            generate_parent_invitation_pdf(identifier, password, parent)

            total_created += 1
            print(f"✅ User created: {user.username} ({parent.full_name})")

    print(f"\n🎉 Total parent accounts created: {total_created}")
    return total_created


def generate_all_parent_pdfs(skip_existing=True):
    folder = os.path.join(settings.MEDIA_ROOT, "parent_invitations")
    os.makedirs(folder, exist_ok=True)

    print("Saving PDFs to:", folder)

    credentials = ParentAccountCredential._base_manager.select_related(
        "parent")

    generated = 0
    skipped = 0

    for cred in credentials:
        parent = cred.parent

        filename = os.path.join(
            folder,
            f"{cred.identifier}_{parent.last_name}_{parent.first_name}.pdf"
        )

        if skip_existing and os.path.exists(filename):
            skipped += 1
            print(f"⏭️ Skipping existing: {filename}")
            continue

        try:
            generate_parent_invitation_pdf(
                cred.identifier,
                cred.password,
                parent
            )
            generated += 1
            print(f"✅ Generated for {parent.full_name}")

        except Exception as e:
            print(f"❌ Error for {parent}: {e}")

    print(f"\nDone. Generated: {generated}, Skipped: {skipped}")


def sync_family_parents_students():
    families = Family._base_manager.prefetch_related(
        "parents",
        "students",
        "parents__card_accounts"
    )

    updated_count = 0

    print(f"Families found: {families.count()}")

    for family in families:
        print(f"\n📦 Family: {family}")

        for parent in family.parents.all():
            print(f"Parent: {parent}")

            # Get existing card IDs once (FAST + SAFE)
            parent_card_ids = set(
                parent.card_accounts.values_list("id", flat=True))

            for student in family.students.all():
                print(f"Student: {student}")

                if not student.card_account:
                    print("      ⚠️ No card account for student")
                    continue

                if student.card_account.id not in parent_card_ids:
                    parent.card_accounts.add(student.card_account)
                    parent_card_ids.add(
                        student.card_account.id)  # keep in sync

                    print(
                        f"      ✅ Added card {student.card_account.card_number} to parent")
                    updated_count += 1
                else:
                    print("      ℹ️ Already linked")

    print(f"\n✅ Synced {updated_count} parent-student card account links.")


# -----------------------------------------------------
# Cards Synchronization with Profiles
# -----------------------------------------------------
def bind_student_card(last_name, first_name):
    """
    Finds a CardAccount of type STUDENT matching the given name
    and binds it to the corresponding StudentProfile if not already linked.

    Returns:
        StudentProfile instance if successful, None otherwise.
    """
    try:
        # Find the card account
        card = CardAccount._base_manager.get(
            holder_type=CardAccount.HolderType.STUDENT,
            holder_last_name__iexact=last_name.strip(),
            holder_first_name__iexact=first_name.strip()
        )
    except CardAccount.DoesNotExist:
        print(f"No student card found for: {last_name} {first_name}")
        return None
    except CardAccount.MultipleObjectsReturned:
        print(
            f"Multiple student cards found for: {last_name} {first_name}, taking the first one.")
        card = CardAccount._base_manager.filter(
            holder_type=CardAccount.HolderType.STUDENT,
            holder_last_name__iexact=last_name.strip(),
            holder_first_name__iexact=first_name.strip()
        ).first()

    # Find the student profile
    student_qs = StudentProfile._base_manager.filter(
        first_name__iexact=first_name.strip(),
        last_name__iexact=last_name.strip()
    )

    if not student_qs.exists():
        print(f"No StudentProfile found for: {last_name} {first_name}")
        return None

    student = student_qs.first()

    # Bind the card if not already linked
    if student.card_account != card:
        student.card_account = card
        student.save(update_fields=["card_account"])
        print(
            f"✅ Linked card {card.card_number} to student {student.full_name()}")
    else:
        print(
            f"ℹ️ Student {student.full_name()} already linked to card {card.card_number}")

    return student


def bind_employee_card(last_name, first_name):
    """
    Finds a CardAccount of type EMPLOYEE matching the given name
    and binds it to the corresponding EmployeeProfile if not already linked.

    Returns:
        EmployeeProfile instance if successful, None otherwise.
    """
    try:
        # Find the card account
        card = CardAccount._base_manager.get(
            holder_type=CardAccount.HolderType.EMPLOYEE,
            holder_last_name__iexact=last_name.strip(),
            holder_first_name__iexact=first_name.strip()
        )
    except CardAccount.DoesNotExist:
        print(f"No employee card found for: {last_name} {first_name}")
        return None
    except CardAccount.MultipleObjectsReturned:
        print(
            f"Multiple employee cards found for: {last_name} {first_name}, taking the first one.")
        card = CardAccount._base_manager.filter(
            holder_type=CardAccount.HolderType.EMPLOYEE,
            holder_last_name__iexact=last_name.strip(),
            holder_first_name__iexact=first_name.strip()
        ).first()

    # Find the employee profile
    employee_qs = EmployeeProfile._base_manager.filter(
        first_name__iexact=first_name.strip(),
        last_name__iexact=last_name.strip()
    )

    if not employee_qs.exists():
        print(f"No EmployeeProfile found for: {last_name} {first_name}")
        return None

    employee = employee_qs.first()

    # Bind the card if not already linked
    if employee.card_account != card:
        employee.card_account = card
        employee.save(update_fields=["card_account"])
        print(
            f"✅ Linked card {card.card_number} to employee {employee.full_name()}")
    else:
        print(
            f"ℹ️ Employee {employee.full_name()} already linked to card {card.card_number}")

    return employee


def sync_all_profiles_cards():
    """
    Sync all unlinked StudentProfiles and EmployeeProfiles with their CardAccounts.
    Generates new CardAccounts sequentially based on the last created card in that holder type.
    """
    TYPE_CODES = {
        CardAccount.HolderType.STUDENT: "EL",
        CardAccount.HolderType.EMPLOYEE: "PR",
    }

    # -----------------------------
    # Sync students
    # -----------------------------
    students = StudentProfile._base_manager.filter(card_account__isnull=True)
    print(f"Found {students.count()} students without cards.")

    student_linked = 0
    student_failed = 0

    for student in students:
        org = getattr(student, "organization", None)
        if not org:
            print(
                f"⚠️ Student {student.full_name} has no organization, skipping")
            student_failed += 1
            continue

        holder_type = CardAccount.HolderType.STUDENT
        type_code = TYPE_CODES[holder_type]

        # Lock last card for this org & holder type
        last_card = (
            CardAccount.objects
            .select_for_update()
            .filter(organization=org, holder_type=holder_type)
            .order_by("-created_at")
            .first()
        )

        if last_card and last_card.card_number:
            prefix_len = len(org.card_prefix + type_code)
            try:
                # strip prefix and leading zeros, get integer
                serial = int(last_card.card_number[prefix_len:]) + 1
            except ValueError:
                serial = 1
        else:
            serial = 1

        # Construct new card_number
        card_number = f"{org.card_prefix}{type_code}{serial:05d}"

        # will use our generator and override card number
        card = generate_card_for_profile(student)
        if card:
            # Override card number to respect sequential serial
            card.card_number = card_number
            card.save(update_fields=["card_number"])
            print(
                f"✅ Generated card {card.card_number} for student {student.full_name}")
            student_linked += 1
        else:
            print(f"❌ Failed to generate card for student {student.full_name}")
            student_failed += 1

    print(f"\nStudents linked: {student_linked}, failed: {student_failed}")

    # -----------------------------
    # Sync employees
    # -----------------------------
    employees = EmployeeProfile._base_manager.filter(card_account__isnull=True)
    print(f"\nFound {employees.count()} employees without cards.")

    employee_linked = 0
    employee_failed = 0

    for employee in employees:
        org = getattr(employee, "organization", None)
        if not org:
            print(
                f"⚠️ Employee {employee.full_name} has no organization, skipping")
            employee_failed += 1
            continue

        holder_type = CardAccount.HolderType.EMPLOYEE
        type_code = TYPE_CODES[holder_type]

        # Lock last card for this org & holder type
        last_card = (
            CardAccount.objects
            .select_for_update()
            .filter(organization=org, holder_type=holder_type)
            .order_by("-created_at")
            .first()
        )

        if last_card and last_card.card_number:
            prefix_len = len(org.card_prefix + type_code)
            try:
                # strip prefix and leading zeros, get integer
                serial = int(last_card.card_number[prefix_len:]) + 1
            except ValueError:
                serial = 1
        else:
            serial = 1

        # Construct new card_number
        card_number = f"{org.card_prefix}{type_code}{serial:05d}"

        card = generate_card_for_profile(employee)
        if card:
            # Override card number to respect sequential serial
            card.card_number = card_number
            card.save(update_fields=["card_number"])
            print(
                f"✅ Generated card {card.card_number} for employee {employee.full_name}")
            employee_linked += 1
        else:
            print(
                f"❌ Failed to generate card for employee {employee.full_name}")
            employee_failed += 1

    print(f"\nEmployees linked: {employee_linked}, failed: {employee_failed}")


def find_unlinked_profiles(organization=None):
    print("\nChecking for unlinked students and parents...")

    students = StudentProfile._base_manager.all()
    parents = ParentProfile._base_manager.all()

    if organization:
        students = students.filter(organization=organization)
        parents = parents.filter(organization=organization)
        print(f"Filtering by organization: {organization}")
    else:
        print("Running for all organizations")

    students_without_family = students.filter(families__isnull=True).distinct()
    parents_without_family = parents.filter(families__isnull=True).distinct()

    print(f"\n⚠ Students without family: {students_without_family.count()}")
    for student in students_without_family:
        print(f"  - Student ID: {student.id}")

    print(f"\n⚠ Parents without family: {parents_without_family.count()}")
    for parent in parents_without_family:
        print(f"  - Parent ID: {parent.id}")

    print("\n✔ Done.\n")

    return {
        "students": students_without_family,
        "parents": parents_without_family,
    }


# -----------------------------------------------------
# Accounts and Credentials Creation
# -----------------------------------------------------
def create_parent_access_shell(org, limit=200):

    qs = ParentProfile._base_manager.filter(
        organization=org
    ).select_related("organization")

    qs = qs.exclude(account_credential__isnull=False)

    if limit > 0:
        qs = qs[:limit]

    parents = list(qs)

    if not parents:
        print("All parents already have credentials.")
        return 0

    folder = os.path.join(settings.MEDIA_ROOT, "parent_invitations")
    os.makedirs(folder, exist_ok=True)

    total_created = 0

    with transaction.atomic():
        for parent in parents:

            cred = create_parent_access(parent)

            if not cred:
                print(f"⏭ Skipped {parent.full_name}")
                continue

            pdf_path = os.path.join(
                folder,
                f"{cred.identifier}_{parent.last_name}_{parent.first_name}.pdf"
            )

            if not os.path.exists(pdf_path):
                generate_parent_invitation_pdf(
                    cred.identifier,
                    cred.password,
                    parent
                )
                print(f"✅ PDF generated for {parent.full_name}")
            else:
                print(f"⏭ PDF already exists for {parent.full_name}")

            total_created += 1
            print(f"✅ Processed {parent.full_name} ({cred.identifier})")

    print(f"\n🎉 Total parent credentials processed: {total_created}")
    return total_created


def create_student_access_shell(org, limit=200):
    students = (
        StudentProfile._base_manager
        .filter(
            organization=org,
            user__isnull=True,
            card_account__isnull=False,
        )
        .select_related("organization", "card_account")[:limit]
    )

    if not students:
        print("All students already have accounts.")
        return 0

    total_created = 0

    with transaction.atomic():
        for student in students:

            user = create_student_access(student)

            if not user:
                print(f"⏭ Skipped {student.full_name}")
                continue

            total_created += 1
            print(f"✅ Student created: {user.username} ({student.full_name})")

    print(f"\n🎉 Total student accounts created: {total_created}")
    return total_created


def create_employee_access_shell(org, limit=200):
    employees = (
        EmployeeProfile._base_manager
        .filter(
            organization=org,
            user__isnull=True,
            card_account__isnull=False,
        )
        .select_related("organization", "card_account")[:limit]
    )

    if not employees:
        print("All employees already have accounts.")
        return 0

    total_created = 0

    with transaction.atomic():
        for employee in employees:

            user = create_employee_access(employee)

            if not user:
                print(f"⏭ Skipped {employee.full_name}")
                continue

            total_created += 1
            print(f"✅ Employee created: {user.username} ({employee.full_name})")

    print(f"\n🎉 Total employee accounts created: {total_created}")
    return total_created


# -----------------------------------------------------
# Credentials pdf generation
# -----------------------------------------------------
def regenerate_student_pdfs(org=None, limit=200):
    """
    Regenerate invitation PDFs for student credentials.

    Args:
        org: Optional Organization instance (filter by org)
        limit: Max number to process (0 = all)
    """
    qs = StudentAccountCredential._base_manager.select_related(
        "student", "organization")

    if org:
        qs = qs.filter(organization=org)

    if limit > 0:
        qs = qs[:limit]

    if not qs.exists():
        print("No student credentials found.")
        return 0

    total = 0

    for cred in qs:
        try:
            if not cred.student:
                print(f"⏭ Skipping (no student): {cred.identifier}")
                continue

            if not cred.identifier or not cred.password:
                print(f"⏭ Skipping (missing data): {cred}")
                continue

            generate_cardholder_invitation_pdf(
                identifier=cred.identifier,
                password=cred.password,
                cardholder=cred.student
            )

            total += 1
            print(f"✅ PDF regenerated: {cred.identifier}")

        except Exception as e:
            print(f"❌ Failed for {cred.identifier}: {str(e)}")

    print(f"\n🎉 Total PDFs regenerated: {total}")
    return total


def regenerate_employee_pdfs(org=None, limit=200):
    """
    Regenerate invitation PDFs for employee credentials.

    Args:
        org: Optional Organization instance (filter by org)
        limit: Max number to process (0 = all)
    """
    qs = EmployeeAccountCredential._base_manager.select_related(
        "employee", "organization")

    if org:
        qs = qs.filter(organization=org)

    if limit > 0:
        qs = qs[:limit]

    if not qs.exists():
        print("No employee credentials found.")
        return 0

    total = 0

    for cred in qs:
        try:
            if not cred.employee:
                print(f"⏭ Skipping (no employee): {cred.identifier}")
                continue

            if not cred.identifier or not cred.password:
                print(f"⏭ Skipping (missing data): {cred}")
                continue

            generate_cardholder_invitation_pdf(
                identifier=cred.identifier,
                password=cred.password,
                cardholder=cred.employee
            )

            total += 1
            print(f"✅ PDF regenerated: {cred.identifier}")

        except Exception as e:
            print(f"❌ Failed for {cred.identifier}: {str(e)}")

    print(f"\n🎉 Total PDFs regenerated: {total}")
    return total


# -----------------------------------------------------
# Accounts password reset
# -----------------------------------------------------
def reset_student_password(identifier, regenerate=False):
    credential = (
        StudentAccountCredential._base_manager
        .select_related("user", "student")
        .filter(identifier=identifier)
        .first()
    )

    if not credential:
        print("❌ No credential found")
        return False

    user = credential.user

    if regenerate:
        # 🔄 generate a new password
        new_password = generate_password()
        credential.password = new_password
        credential.save(update_fields=["password"])
    else:
        # 🔁 reuse original password
        new_password = credential.password

    # ✅ reset password
    user.set_password(new_password)
    user.save(update_fields=["password"])

    print(f"✅ Password reset for {user.username}")

    # 📄 regenerate PDF after commit
    transaction.on_commit(lambda: generate_cardholder_invitation_pdf(
        identifier=credential.identifier,
        password=new_password,
        cardholder=credential.student
    ))

    return True


def reset_employee_password(identifier, regenerate=False):
    credential = (
        EmployeeAccountCredential._base_manager
        .select_related("user", "employee")
        .filter(identifier=identifier)
        .first()
    )

    if not credential:
        print("❌ No credential found")
        return False

    user = credential.user

    if regenerate:
        # 🔄 generate a new password
        new_password = generate_password()
        credential.password = new_password
        credential.save(update_fields=["password"])
    else:
        # 🔁 reuse original password
        new_password = credential.password

    # ✅ reset password
    user.set_password(new_password)
    user.save(update_fields=["password"])

    print(f"✅ Password reset for {user.username}")

    # 📄 regenerate PDF after commit
    transaction.on_commit(lambda: generate_cardholder_invitation_pdf(
        identifier=credential.identifier,
        password=new_password,
        cardholder=credential.employee
    ))

    return True


def reset_parent_password(identifier, regenerate=False):
    credential = (
        ParentAccountCredential._base_manager
        .select_related("user", "parent")
        .filter(identifier=identifier)
        .first()
    )

    if not credential:
        print("❌ No credential found")
        return False

    user = credential.user

    if regenerate:
        # 🔄 generate a new password
        new_password = generate_password()
        credential.password = new_password
        credential.save(update_fields=["password"])
    else:
        # 🔁 reuse original password
        new_password = credential.password

    # ✅ reset password
    user.set_password(new_password)
    user.save(update_fields=["password"])

    print(f"✅ Password reset for {user.username}")

    # 📄 regenerate PDF after commit
    transaction.on_commit(lambda: generate_parent_invitation_pdf(
        identifier=credential.identifier,
        password=new_password,
        parent=credential.parent
    ))

    return True
