from typing import Final, Optional, TypedDict

from django.core.management.base import BaseCommand, CommandError
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.db.models.signals import post_save
from accounts.models import CustomUser, Profile, UserOrganizationRole
from accounts.signals import create_or_update_user_profile
from cards.models import CardAccount
from organizations.models import Organization, ParentProfile, StudentProfile
import secrets
import string

User = get_user_model()

ORG_NAME = "Cours Lumière"


class TestStudentSpec(TypedDict):
    student_id: str
    first_name: str
    last_name: str
    email: str
    gender: str
    parent_username: str
    username: str


TEST_STUDENT_SPEC: Final[TestStudentSpec] = {
    "student_id": "enfant_parent_001",
    "first_name": "Enfant",
    "last_name": "Parent",
    "email": "enfant_parent_001@cafete.com",
    "gender": "female",
    "parent_username": "parent_001",
    "username": "cardholder_001",
}

# Users specification
USERS_SPEC = [
    # Parents
    {"username": "parent_001", "last_name": "Parent", "first_name": "001",
     "email": "parent_1@cafete.com", "group_name": "Parent", "role": UserOrganizationRole.Role.PARENT,
     "is_staff": False, "is_platform_admin": False},
    {"username": "cardholder_001", "last_name": "Parent", "first_name": "Enfant",
     "email": "cardholder_1@cafete.com", "group_name": "Cardholder", "role": UserOrganizationRole.Role.CARDHOLDER,
     "is_staff": False, "is_platform_admin": False},

    # Vendors
    {"username": "vendeur_001", "last_name": "Vendeur", "first_name": "001",
     "email": "vendeur_1@cafete.com", "group_name": "Vendor", "role": UserOrganizationRole.Role.VENDOR,
     "is_staff":True, "is_platform_admin": False},
    {"username": "vendeur_002", "last_name": "Vendeur", "first_name": "002",
     "email": "vendeur_2@cafete.com", "group_name": "Vendor", "role": UserOrganizationRole.Role.VENDOR,
     "is_staff":True, "is_platform_admin": False},
    {"username": "vendeur_003", "last_name": "Vendeur", "first_name": "003",
     "email": "vendeur_3@cafete.com", "group_name": "Vendor", "role": UserOrganizationRole.Role.VENDOR,
     "is_staff":True, "is_platform_admin": False},
    {"username": "vendeur_004", "last_name": "Vendeur", "first_name": "004",
     "email": "vendeur_4@cafete.com", "group_name": "Vendor", "role": UserOrganizationRole.Role.VENDOR,
     "is_staff":True, "is_platform_admin": False},

    # Cashiers
    {"username": "caissier_001", "last_name": "Caissier", "first_name": "001",
     "email": "caissier_1@cafete.com", "group_name": "Cashier", "role": UserOrganizationRole.Role.CASHIER,
     "is_staff":True, "is_platform_admin": False},
    {"username": "caissier_002", "last_name": "Caissier", "first_name": "002",
     "email": "caissier_2@cafete.com", "group_name": "Cashier", "role": UserOrganizationRole.Role.CASHIER,
     "is_staff":True, "is_platform_admin": False},

    # Supervisors
    {"username": "superviseur_001", "last_name": "Superviseur", "first_name": "001",
     "email": "superviseur_1@cafete.com", "group_name": "Supervisor", "role": UserOrganizationRole.Role.SUPERVISOR,
     "is_staff":True, "is_platform_admin": False},
    {"username": "superviseur_002", "last_name": "Superviseur", "first_name": "002",
     "email": "superviseur_2@cafete.com", "group_name": "Supervisor", "role": UserOrganizationRole.Role.SUPERVISOR,
     "is_staff":True, "is_platform_admin": False},

    # Admins
    {"username": "admin_001", "last_name": "Admin", "first_name": "001",
     "email": "admin_1@cafete.com", "group_name": "Admin", "role": UserOrganizationRole.Role.ADMIN,
     "is_staff":True, "is_platform_admin": False},
    {"username": "super_admin", "last_name": "Super", "first_name": "Admin",
     "email": "superadmin@cafete.com", "group_name": "Admin", "role": UserOrganizationRole.Role.ADMIN,
    "is_staff":True, "is_platform_admin": True},
]

# Default passwords per group
GROUP_PASSWORDS = {
    "Parent": "Parent@1234",
    "Cardholder": "Cardholder@1234",
    "Vendor": "Vendeur@1234",
    "Cashier": "Caissier@1234",
    "Supervisor": "Superviseur@1234",
    "Admin": "Admin@1234",
}

# Optional: function to generate secure random passwords


def generate_password(length=12):
    chars = string.ascii_letters + string.digits + "!@#$%^&*()"
    return "".join(secrets.choice(chars) for _ in range(length))


class Command(BaseCommand):
    help = (
        "Creates users for workers (Vendor, Cashier, Supervisor, Admin) for "
        f'organization "{ORG_NAME}", with roles and groups. Idempotent; use '
        "--force-password to reset passwords."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--force-password",
            action="store_true",
            help="Reset passwords according to group defaults for all users.",
        )

    def handle(self, *args, **options):
        force_password = options["force_password"]

        try:
            org = Organization.objects.first()
        except Organization.DoesNotExist:
            raise CommandError(f'Organization "{ORG_NAME}" not found.')

        # Create groups if they do not exist
        group_names = {s["group_name"] for s in USERS_SPEC}
        groups = {}
        for name in group_names:
            group, _ = Group.objects.get_or_create(name=name)
            groups[name] = group

        created_count = 0

        for spec in USERS_SPEC:
            user = User.objects.filter(username=spec["username"]).first()
            password = GROUP_PASSWORDS.get(
                spec["group_name"], generate_password())

            if user is None:
                # Disconnect profile signals temporarily to avoid auto-creation issues
                post_save.disconnect(
                    create_or_update_user_profile, sender=CustomUser)
                try:
                    user = User.objects.create_user(
                        spec["email"],
                        password,
                        username=spec["username"],
                        first_name=spec["first_name"],
                        last_name=spec["last_name"],
                        is_platform_admin=spec["is_platform_admin"],
                        is_active=True,
                    )
                    Profile.objects.get_or_create(
                        user=user, defaults={"current_organization": None}
                    )
                finally:
                    post_save.connect(
                        create_or_update_user_profile, sender=CustomUser)

                created_count += 1
                self.stdout.write(f"  Created user: {user.username}")
            else:
                if force_password:
                    user.set_password(password)
                    user.is_active = True
                    user.save(update_fields=["password", "is_active"])
                    self.stdout.write(f"  Updated password: {user.username}")

            # Assign organization role
            UserOrganizationRole.objects.get_or_create(
                user=user,
                organization=org,
                defaults={"role": spec["role"]},
            )

            # Ensure profile is linked to org
            profile, _ = Profile.objects.get_or_create(
                user=user,
                defaults={"current_organization": None},
            )
            if profile.current_organization_id != org.id:
                profile.current_organization = org
                profile.save(update_fields=["current_organization"])

            # Assign group
            group = groups[spec["group_name"]]
            user.groups.clear()
            user.groups.add(group)

        self.stdout.write(
            self.style.SUCCESS(
                f"Done. {created_count} user(s) created; workers configured for {ORG_NAME}."
            )
        )
        self.stdout.write(
            "Usernames: " + ", ".join(s["username"] for s in USERS_SPEC))
        self._ensure_test_student(org=org)

    def _ensure_test_student(self, *, org: Organization) -> None:
        parent_username: str = TEST_STUDENT_SPEC["parent_username"]
        parent_email: Optional[str] = next(
            (spec["email"] for spec in USERS_SPEC if spec["username"] == parent_username),
            None,
        )
        if parent_email is None:
            self.stdout.write(self.style.WARNING("Aucun parent de test trouvé pour créer l'élève."))
            return
        student_user: Optional[User] = User.objects.filter(
            username=TEST_STUDENT_SPEC["username"]
        ).first()
        if student_user is None:
            self.stdout.write(self.style.WARNING("Aucun utilisateur cardholder de test trouvé pour l'élève."))
        student: Optional[StudentProfile] = StudentProfile.objects.filter(
            organization=org,
            student_id=TEST_STUDENT_SPEC["student_id"],
        ).first()

        if student is None and student_user is not None:
            student = StudentProfile.objects.filter(user=student_user).first()

        created: bool = False
        if student is None:
            student = StudentProfile.objects.create(
                organization=org,
                student_id=TEST_STUDENT_SPEC["student_id"],
                first_name=TEST_STUDENT_SPEC["first_name"],
                last_name=TEST_STUDENT_SPEC["last_name"],
                email=TEST_STUDENT_SPEC["email"],
                gender=TEST_STUDENT_SPEC["gender"],
                parent_email_list=parent_email,
                user=student_user,
                is_active=True,
            )
            created = True
        else:
            updated_fields = []
            for field, value in (
                ("first_name", TEST_STUDENT_SPEC["first_name"]),
                ("last_name", TEST_STUDENT_SPEC["last_name"]),
                ("email", TEST_STUDENT_SPEC["email"]),
                ("gender", TEST_STUDENT_SPEC["gender"]),
                ("parent_email_list", parent_email),
                ("student_id", TEST_STUDENT_SPEC["student_id"]),
                ("organization", org),
            ):
                if getattr(student, field) != value:
                    setattr(student, field, value)
                    updated_fields.append(field)
            if student.user_id != getattr(student_user, "id", None):
                student.user = student_user
                updated_fields.append("user")
            if updated_fields:
                student.save(update_fields=updated_fields)

        action: str = "créé" if created else "mis à jour"
        self.stdout.write(f"  Élève fictif {action}: {student.first_name} {student.last_name}")

        card_account: Optional[CardAccount] = None
        if student_user is not None:
            card_account = CardAccount.objects.filter(
                organization=org,
                user=student_user,
            ).first()
            if card_account is None:
                holder_first = student.first_name or student_user.first_name or "Enfant"
                holder_last = student.last_name or student_user.last_name or "Parent"
                raw_identifier = org.allocate_card_identifier()
                card_account = CardAccount.objects.create(
                    organization=org,
                    user=student_user,
                    card_number=raw_identifier.replace("-", ""),
                    status=CardAccount.Status.ACTIVE,
                    holder_type=CardAccount.HolderType.STUDENT,
                    holder_first_name=holder_first,
                    holder_last_name=holder_last,
                )
                self.stdout.write("  Carte créée pour l'élève test.")

        if card_account is not None and student.card_account_id != card_account.id:
            student.card_account = card_account
            student.save(update_fields=["card_account"])
            self.stdout.write("  Carte liée au profil élève.")

        parent_profile: Optional[ParentProfile] = ParentProfile.objects.filter(
            organization=org,
            user__username=parent_username,
        ).first()
        if parent_profile is None:
            self.stdout.write(self.style.WARNING("Aucun profil parent trouvé pour associer la carte."))
            return

        if card_account is not None:
            parent_profile.card_accounts.add(card_account)
            self.stdout.write("  Carte ajoutée au parent parent_001.")
