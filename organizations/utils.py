

import csv
from io import TextIOWrapper
import random
import string
from phonenumber_field.phonenumber import to_python
from datetime import datetime
from accounts.models import UserOrganizationRole
from cards.shell import generate_card_for_profile
from organizations.services.credentials_generator import generate_password, get_next_parent_serial
from utils import get_clean_csv_reader
from .models import *

import logging
logger = logging.getLogger(__name__)

def random_suffix(length=3):
    """Generate a random lowercase string of given length for username collisions."""
    return ''.join(random.choices(string.ascii_lowercase, k=length))


def import_parents_from_csv(
    file,
    organization=None,
    request=None,
    **kwargs
):
    wrapper = TextIOWrapper(file, encoding="utf-8-sig")
    reader = csv.DictReader(wrapper)

    reader.fieldnames = [h.strip().lower() for h in reader.fieldnames]

    created_count = 0

    for row in reader:
        row = {k.strip().lower(): (v or "").strip() for k, v in row.items()}

        # PHONE
        phone_number = None
        phone_raw = row.get("phone_number")

        if phone_raw:
            try:
                parsed = to_python(phone_raw)
                if parsed and parsed.is_valid():
                    phone_number = str(parsed)
            except Exception:
                pass

        # Skip empty
        if not any([
            row.get("first_name"),
            row.get("last_name"),
            row.get("email"),
        ]):
            continue

        ParentProfile.objects.create(
            organization=organization,
            first_name=row.get("first_name"),
            last_name=row.get("last_name"),
            email=row.get("email"),
            gender=row.get("gender"),
            phone_number=phone_number,
            allergies=row.get("allergies") or None,
        )

        created_count += 1

    return created_count


def import_students_from_csv(
    file,
    organization=None,
    request=None,
    **kwargs
):
    created_count = 0

    for row in get_clean_csv_reader(file):

        classroom = None
        classroom_name = (row.get("classroom_name") or "").strip()

        if classroom_name:
            classroom = Classroom.objects.filter(
                name=classroom_name,
                organization=organization
            ).first()

        # DATE
        date_of_birth = None
        dob_str = row.get("date_of_birth")

        if dob_str:
            try:
                date_of_birth = datetime.strptime(dob_str, "%d/%m/%Y").date()
            except Exception:
                pass

        # Skip empty
        if not any([
            row.get("first_name"),
            row.get("last_name"),
            row.get("email"),
        ]):
            continue

        StudentProfile.objects.create(
            organization=organization,
            classroom=classroom,
            student_id=row.get("student_id"),
            last_name=row.get("last_name"),
            first_name=row.get("first_name"),
            gender=row.get("gender"),
            email=row.get("email"),
            allergies=row.get("allergies") or None,
            parent_email_list=row.get("parent_email_list") or None,
            date_of_birth=date_of_birth,
        )

        created_count += 1

    return created_count


def import_employees_from_csv(
    file,
    organization=None,
    request=None,
    **kwargs
):
    created_count = 0

    for row in get_clean_csv_reader(file):

        if not any([
            row.get("first_name"),
            row.get("last_name"),
            row.get("email"),
        ]):
            continue

        EmployeeProfile.objects.create(
            organization=organization,
            first_name=row.get("first_name"),
            last_name=row.get("last_name"),
            email=row.get("email"),
            gender=row.get("gender"),
            phone_number=row.get("phone_number") or None,
            department=row.get("department") or None,
            allergies=row.get("allergies") or None,
            employee_id=row.get("employee_id") or None,
        )

        created_count += 1

    return created_count


def import_classrooms_from_csv(
    file,
    organization=None,
    request=None,
    **kwargs
):
    created_count = 0

    EDU_LEVEL_MAP = {
        "maternelle": Classroom.EducationLevel.PRESCHOOL,
        "preschool": Classroom.EducationLevel.PRESCHOOL,
        "primaire": Classroom.EducationLevel.PRIMARY,
        "primary": Classroom.EducationLevel.PRIMARY,
        "college": Classroom.EducationLevel.MIDDLE,
        "collège": Classroom.EducationLevel.MIDDLE,
        "middle": Classroom.EducationLevel.MIDDLE,
        "middle school": Classroom.EducationLevel.MIDDLE,
        "junior high": Classroom.EducationLevel.MIDDLE,
        "junior secondary school": Classroom.EducationLevel.MIDDLE,
        "lycee": Classroom.EducationLevel.HIGH,
        "lycée": Classroom.EducationLevel.HIGH,
        "high": Classroom.EducationLevel.HIGH,
        "high school": Classroom.EducationLevel.HIGH,
        "senior high": Classroom.EducationLevel.HIGH,
        "senior secondary school": Classroom.EducationLevel.HIGH,
        "diploma": Classroom.EducationLevel.DIPLOMA,
        "post bac": Classroom.EducationLevel.DIPLOMA,
    }

    for row in get_clean_csv_reader(file):

        name = (row.get("name") or "").strip()
        edu_raw = (row.get("education_level") or "").strip().lower()

        if not name or not edu_raw:
            continue

        edu_level = EDU_LEVEL_MAP.get(edu_raw)

        if not edu_level:
            continue  # silently skip invalid values (or log later)

        Classroom.objects.create(
            organization=organization,
            name=name,
            education_level=edu_level,
        )

        created_count += 1

    return created_count


def link_student_card_to_parent(parent_profile, student_profile, verbose=True):
    """
    Link a student's card account to a parent profile.

    Usage in Django shell:
        from organizations.utils import link_student_card_to_parent
        from organizations.models import ParentProfile, StudentProfile

        # By ID
        parent = ParentProfile.objects.get(id='uuid-here')
        student = StudentProfile.objects.get(id='uuid-here')
        link_student_card_to_parent(parent, student)

        # By email
        parent = ParentProfile.objects.get(email='parent@example.com')
        student = StudentProfile.objects.get(email='student@example.com')
        link_student_card_to_parent(parent, student)

    Args:
        parent_profile: ParentProfile instance
        student_profile: StudentProfile instance
        verbose: Print status messages (default True)

    Returns:
        dict with status and message
    """
    from cards.models import CardAccount

    # Verify both profiles exist
    if not parent_profile:
        return {"status": "error", "message": "Parent profile not found"}

    if not student_profile:
        return {"status": "error", "message": "Student profile not found"}

    # Check if student has a card account
    try:
        card_account = student_profile.card_account
    except CardAccount.DoesNotExist:
        msg = f"Student '{student_profile.full_name}' does not have a card account"
        if verbose:
            print(f"❌ {msg}")
        return {"status": "error", "message": msg}

    # Check if already linked
    if parent_profile.card_accounts.filter(id=card_account.id).exists():
        msg = f"Card account '{card_account.card_number}' is already linked to parent '{parent_profile.full_name}'"
        if verbose:
            print(f"ℹ️  {msg}")
        return {"status": "info", "message": msg}

    # Link the card account to the parent
    parent_profile.card_accounts.add(card_account)

    msg = f"✅ Successfully linked card '{card_account.card_number}' (Student: {student_profile.full_name}) to parent '{parent_profile.full_name}'"
    if verbose:
        print(msg)

    return {
        "status": "success",
        "message": msg,
        "parent": parent_profile.full_name,
        "student": student_profile.full_name,
        "card_number": card_account.card_number
    }


def link_family_students_to_parent(parent_profile, family=None, verbose=True):
    """
    Link all students in a family to a parent profile.
    If family is not specified, links all students from all families the parent belongs to.

    Usage in Django shell:
        from organizations.utils import link_family_students_to_parent
        from organizations.models import ParentProfile, Family

        # Link all students from all families
        parent = ParentProfile.objects.get(email='parent@example.com')
        link_family_students_to_parent(parent)

        # Link students from specific family
        family = Family.objects.get(name='Famille Dupont')
        link_family_students_to_parent(parent, family)

    Args:
        parent_profile: ParentProfile instance
        family: Family instance (optional)
        verbose: Print status messages (default True)

    Returns:
        dict with results summary
    """
    if not parent_profile:
        return {"status": "error", "message": "Parent profile not found"}

    # Get families
    if family:
        families = [family]
    else:
        families = parent_profile.families.all()

    if not families:
        msg = "No families found for this parent"
        if verbose:
            print(f"❌ {msg}")
        return {"status": "error", "message": msg}

    results = {
        "success": [],
        "already_linked": [],
        "no_card": [],
        "errors": []
    }

    for fam in families:
        if verbose:
            print(f"\n📋 Processing family: {fam.name}")

        students = fam.students.all()

        if not students:
            if verbose:
                print(f"   No students in this family")
            continue

        for student in students:
            result = link_student_card_to_parent(
                parent_profile, student, verbose=False)

            if result["status"] == "success":
                results["success"].append(student.full_name)
                if verbose:
                    print(f"   ✅ {student.full_name}")
            elif result["status"] == "info":
                results["already_linked"].append(student.full_name)
                if verbose:
                    print(f"   ℹ️  {student.full_name} (already linked)")
            elif "does not have a card" in result["message"]:
                results["no_card"].append(student.full_name)
                if verbose:
                    print(f"   ⚠️  {student.full_name} (no card account)")
            else:
                results["errors"].append(
                    f"{student.full_name}: {result['message']}")
                if verbose:
                    print(f"   ❌ {student.full_name}: {result['message']}")

    # Summary
    if verbose:
        print(f"\n📊 Summary:")
        print(f"   ✅ Successfully linked: {len(results['success'])}")
        print(f"   ℹ️  Already linked: {len(results['already_linked'])}")
        print(f"   ⚠️  No card account: {len(results['no_card'])}")
        print(f"   ❌ Errors: {len(results['errors'])}")

    return results


def unlink_student_card_from_parent(parent_profile, student_profile, verbose=True):
    """
    Unlink a student's card account from a parent profile.

    Usage in Django shell:
        from organizations.utils import unlink_student_card_from_parent
        from organizations.models import ParentProfile, StudentProfile

        parent = ParentProfile.objects.get(email='parent@example.com')
        student = StudentProfile.objects.get(email='student@example.com')
        unlink_student_card_from_parent(parent, student)

    Args:
        parent_profile: ParentProfile instance
        student_profile: StudentProfile instance
        verbose: Print status messages (default True)

    Returns:
        dict with status and message
    """
    from cards.models import CardAccount

    if not parent_profile:
        return {"status": "error", "message": "Parent profile not found"}

    if not student_profile:
        return {"status": "error", "message": "Student profile not found"}

    # Check if student has a card account
    try:
        card_account = student_profile.card_account
    except CardAccount.DoesNotExist:
        msg = f"Student '{student_profile.full_name}' does not have a card account"
        if verbose:
            print(f"❌ {msg}")
        return {"status": "error", "message": msg}

    # Check if linked
    if not parent_profile.card_accounts.filter(id=card_account.id).exists():
        msg = f"Card account '{card_account.card_number}' is not linked to parent '{parent_profile.full_name}'"
        if verbose:
            print(f"ℹ️  {msg}")
        return {"status": "info", "message": msg}

    # Unlink the card account from the parent
    parent_profile.card_accounts.remove(card_account)

    msg = f"✅ Successfully unlinked card '{card_account.card_number}' (Student: {student_profile.full_name}) from parent '{parent_profile.full_name}'"
    if verbose:
        print(msg)

    return {
        "status": "success",
        "message": msg,
        "parent": parent_profile.full_name,
        "student": student_profile.full_name,
        "card_number": card_account.card_number
    }


def bulk_generate_card_for_profile(queryset, batch_size=100):
    """
    Generate CardAccounts for a queryset of StudentProfile or EmployeeProfile.
    Skips profiles that already have cards.
    """

    total_created = 0

    for profile in queryset.iterator(chunk_size=batch_size):
        try:
            card = generate_card_for_profile(profile)
            if card:
                total_created += 1
        except Exception:
            logger.exception(f"Failed to generate card for profile {profile}")

    logger.info(f"Bulk card generation complete. Created: {total_created}")
    return total_created


def create_student_access(student):
    if not student or student.user or not student.card_account:
        return None

    org = student.organization
    identifier = student.card_account.card_number.upper()

    number_part = ''.join(filter(str.isdigit, identifier))[-4:]
    last_name_word = (student.last_name or "student").split()[0].lower()
    username = f"{last_name_word}_{number_part}"

    password = generate_password()

    user = CustomUser.objects.create_user(
        unique_identifier=identifier,
        username=username,
        first_name=student.first_name or "",
        last_name=student.last_name or "",
        password=password,
        is_active=True
    )

    org_role, _ = UserOrganizationRole.objects.get_or_create(
        user=user,
        organization=org,
        defaults={"role": UserOrganizationRole.Role.CARDHOLDER},
    )

    user.profile.current_organization = org
    user.profile.current_organization_role = org_role
    user.profile.save()

    StudentAccountCredential.objects.create(
        student=student,
        user=user,
        organization=org,
        identifier=identifier,
        password=password
    )

    student.user = user
    student.save(update_fields=["user"])

    return user


def create_employee_access(employee):
    if not employee or employee.user or not employee.card_account:
        return None

    org = employee.organization
    identifier = employee.card_account.card_number.upper()

    number_part = ''.join(filter(str.isdigit, identifier))[-4:]
    last_name_word = (employee.last_name or "employee").split()[0].lower()
    base_username = f"{last_name_word}_{number_part}"

    username = base_username

    for _ in range(5):
        try:
            password = generate_password()

            with transaction.atomic():

                user = CustomUser.objects.create_user(
                    unique_identifier=identifier,
                    username=username,
                    first_name=employee.first_name or "",
                    last_name=employee.last_name or "",
                    password=password,
                    is_active=True
                )

                org_role, _ = UserOrganizationRole.objects.get_or_create(
                    user=user,
                    organization=org,
                    defaults={"role": UserOrganizationRole.Role.CARDHOLDER},
                )

                profile = user.profile
                profile.current_organization = org
                profile.current_organization_role = org_role
                profile.save()

                EmployeeAccountCredential.objects.create(
                    employee=employee,
                    user=user,
                    organization=org,
                    identifier=identifier,
                    password=password
                )

                employee.user = user
                employee.save(update_fields=["user"])

                return user

        except Exception:
            username = f"{base_username}_{random_suffix()}"

    return None


def create_parent_access(parent):
    if not parent:
        return None

    # Prevent duplicates
    existing = ParentAccountCredential.objects.filter(parent=parent).select_related("user").first()
    if existing:
        return existing.user

    org = parent.organization
    serial = get_next_parent_serial(org)

    identifier = f"{org.card_prefix}PA{serial:05d}"
    password = generate_password()

    # 1. Create user account
    user = CustomUser.objects.create_user(
        unique_identifier=identifier,
        username=identifier.lower(),
        first_name=parent.first_name or "",
        last_name=parent.last_name or "",
        password=password,
        is_active=True
    )

    # 2. Attach organization role
    org_role, _ = UserOrganizationRole.objects.get_or_create(
        user=user,
        organization=org,
        defaults={"role": UserOrganizationRole.Role.PARENT},
    )

    # 3. Link profile (if you have one like employee)
    user.profile.current_organization = org
    user.profile.current_organization_role = org_role
    user.profile.save()

    # 4. Create credential record
    credential = ParentAccountCredential.objects.create(
        parent=parent,
        user=user,
        organization=org,
        identifier=identifier,
        password=password
    )

    return credential

