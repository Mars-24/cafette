from accounts.models import CustomUser
import uuid
from phonenumber_field.modelfields import PhoneNumberField
from django.core.exceptions import ValidationError
import secrets
from datetime import timedelta
from django.db import models
from django.utils import timezone
from django.utils.translation import gettext_lazy as _
from base.models import BaseModel, BaseModelAlt, OrganizationScopedModel, ActivatableModel
from cafette.tenant import TenantManager
from django.utils.text import slugify
import re
import secrets
import qrcode
import io
import base64
from cryptography.fernet import Fernet
from utils import days_before_expirartion
from django.conf import settings

# --------------------------------------
# App-wide Fernet key (store securely!)
# --------------------------------------
QR_FERNET_KEY = settings.QR_FERNET_KEY.encode()  # bytes
qr_fernet = Fernet(QR_FERNET_KEY)


class Organization(ActivatableModel):
    """
    Tenant root.
    Everything (cards, inventory, transactions, family codes, staff visibility)
    is scoped to an Organization.
    """

    class OrganizationType(models.TextChoices):
        SCHOOL = "school", _("School")
        COMPANY = "company", _("Company")
        OTHER = "other", _("Other")

    name = models.CharField(max_length=180, unique=True,
                            verbose_name=_("Name"))
    slug = models.SlugField(max_length=200, unique=True,
                            blank=True, verbose_name=_("Slug"))
    organization_type = models.CharField(
        max_length=20, choices=OrganizationType.choices, default=OrganizationType.OTHER, verbose_name=_("Type"))

    # Optional contact info
    email = models.EmailField(blank=True, null=True, verbose_name=_("Email"))
    phone_number = models.CharField(
        max_length=32, blank=True, null=True, verbose_name=_("Phone"))
    address = models.CharField(
        max_length=255, blank=True, null=True, verbose_name=_("Address"))

    # Tenant status
    is_active = models.BooleanField(default=True, verbose_name=_("Active"))

    # --- Card issuance / identifier rules ---
    # Used to generate card identifiers like: SCH-000123 or CMP-000045
    card_prefix = models.CharField(max_length=4, unique=True, verbose_name=_(
        "Card prefix"), help_text=_("Prefix used when generating card identifiers (e.g., SCH, CMP)."))
    next_card_number = models.PositiveIntegerField(default=1, verbose_name=_(
        "Next card number"), help_text=_("Incremented each time a new card is issued for this organization."))
    next_card_recharge_number = models.PositiveIntegerField(default=1, verbose_name=_(
        "Next card recharge number"), help_text=_("Incremented each time a new card recharge is created for this organization."))

    # --- Operational settings (minimal) ---
    currency = models.CharField(
        max_length=10, default="FCFA", verbose_name=_("Currency"))
    low_balance_threshold = models.PositiveIntegerField(default=0, verbose_name=_(
        "Low balance threshold"), help_text=_("Optional: used for alerts/flags when a card balance is low."))

    model_icon = 'fa-solid fa-building'

    class Meta:
        verbose_name = _("Organization")
        verbose_name_plural = _("Organizations")
        ordering = ("name",)

    def __str__(self):
        return self.name

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = slugify(self.name)[:200]

        # Auto-generate prefix only if not set
        if not self.card_prefix:
            words = re.findall(r"[A-Za-z]+", self.name)

            if len(words) >= 2:
                # Take first letter of each word
                prefix = "".join(word[0] for word in words[:4])
            else:
                # Single word → take first 3–4 letters
                prefix = words[0][:4]

            self.card_prefix = prefix.upper()

        super().save(*args, **kwargs)

    def allocate_card_identifier(self):
        """
        Returns the next identifier and increments the sequence safely.
        Call this from your card issuance service inside a transaction.
        """
        prefix = (self.card_prefix or self.slug or "ORG").upper()
        identifier = f"{prefix}-{self.next_card_number:06d}"
        self.next_card_number += 1
        self.save(update_fields=["next_card_number", "updated_at"])
        return identifier

    def clean(self):
        super().clean()
        if self.pk:
            old = Organization.objects.filter(pk=self.pk).values(
                "card_prefix", "next_card_number"
            ).first()

            if old and old["card_prefix"] != self.card_prefix and old["next_card_number"] > 1:
                raise ValidationError({
                    "card_prefix": _("Cannot change card prefix after cards have been issued.")
                })

        if self.card_prefix:
            prefix = self.card_prefix.strip().upper()
            if not (3 <= len(prefix) <= 4):
                raise ValidationError(
                    {"card_prefix": _(
                        "Card prefix must be 3 or 4 characters long.")}
                )
            self.card_prefix = prefix


class Family(OrganizationScopedModel, ActivatableModel):
    """
    Represents a family within the organization.
    Parents can scan a QR code to join a family and link to one or more students.
    """
    TENANT_FILTER = "organization"
    objects = TenantManager()

    name = models.CharField(max_length=128, verbose_name=_("Family Name"))

    # Relationships
    parents = models.ManyToManyField(
        "ParentProfile",
        related_name="families",
        verbose_name=_("Parents"),
        blank=True
    )
    students = models.ManyToManyField(
        "StudentProfile",
        related_name="families",
        verbose_name=_("Students"),
        blank=True
    )

    # QR code for joining
    qr_code_token = models.CharField(
        max_length=256,
        unique=True,
        db_index=True,
        verbose_name=_("QR Code Token"),
        editable=False
    )

    created_at = models.DateTimeField(
        auto_now_add=True, verbose_name=_("Created At"))

    model_icon = 'fa-solid fa-people-roof'

    class Meta:
        verbose_name = _("Family")
        verbose_name_plural = _("Families")
        indexes = [
            models.Index(fields=["qr_code_token"]),
            models.Index(fields=["organization", "created_at"]),
        ]

    def save(self, *args, **kwargs):
        if not self.qr_code_token:
            raw_token = secrets.token_urlsafe(16)
            self.qr_code_token = qr_fernet.encrypt(raw_token.encode()).decode()
        super().save(*args, **kwargs)

    def add_student(self, student_profile):
        self.students.add(student_profile)

        # Add the student's card account to all parents in this family
        if student_profile.card_account:
            for parent in self.parents.all():
                parent.card_accounts.add(student_profile.card_account)

    def add_parent(self, parent_profile):
        self.parents.add(parent_profile)

        # Add all students' card accounts to the new parent
        for student in self.students.all():
            if student.card_account:
                parent_profile.card_accounts.add(student.card_account)

    def get_qr_code_base64(self):
        if not self.qr_code_token:
            raise ValueError("QR code token is missing.")

        qr = qrcode.QRCode(version=1, box_size=10, border=4)
        qr.add_data(self.qr_code_token)
        qr.make(fit=True)
        img = qr.make_image(fill_color="black", back_color="white")

        buffered = io.BytesIO()
        img.save(buffered, format="PNG")
        img_str = base64.b64encode(buffered.getvalue()).decode()
        return f"data:image/png;base64,{img_str}"


GENDER_CHOICES = (
    ('male', _('M')),
    ('female', _('F')))


class ParentProfile(OrganizationScopedModel, ActivatableModel):
    """
    Parent-specific data and relationships.
    Parents are NOT cardholders and have no organization permissions.
    """
    TENANT_FILTER = "organization"
    objects = TenantManager()

    organization = models.ForeignKey(Organization, on_delete=models.PROTECT,
                                     blank=True, null=True, related_name="parent_profiles")

    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
                                blank=True, null=True, related_name="parent_profile")

    # Enforce on user
    first_name = models.CharField(
        max_length=150, blank=True, null=True, verbose_name=_("First Name"))

    last_name = models.CharField(
        max_length=150, blank=True, null=True, verbose_name=_("Last Name"))

    gender = models.CharField(max_length=10, choices=GENDER_CHOICES,
                              blank=True, null=True, verbose_name=_("Gender"))
    # Email required (NOT nullable)
    email = models.EmailField(
        # unique=True,
        blank=True, null=True, verbose_name=_("Email"))

    phone_number = PhoneNumberField(
        # unique=True,
        blank=True, null=True, verbose_name=_("Phone number"))

    card_accounts = models.ManyToManyField(
        "cards.CardAccount",
        blank=True,
        related_name="parents",
        verbose_name=_("Linked student cards"))

    # Optional: allergies for better UX
    allergies = models.CharField(
        max_length=500, blank=True, null=True, verbose_name=_("Allergies"))

    model_icon = 'fa-solid fa-user-shield'

    class Meta:
        verbose_name = _("Parent")
        verbose_name_plural = _("Parents")

    @property
    def full_name(self):
        return f"{self.last_name} {self.first_name}"

    def __str__(self):
        return f"Parent: {self.last_name} {self.first_name}"

    def children(self):
        return self.card_accounts.count()


class StudentProfile(OrganizationScopedModel, ActivatableModel):
    """
    Extra school-specific fields for a cardholder whose holder_type = STUDENT.
    """
    TENANT_FILTER = "organization"
    objects = TenantManager()

    organization = models.ForeignKey(Organization, on_delete=models.PROTECT,
                                     blank=True, null=True, related_name="student_profiles")

    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
                                blank=True, null=True, related_name="student_profile")
    # Enforce on user
    first_name = models.CharField(
        max_length=150, blank=True, null=True, verbose_name=_("First Name"))

    last_name = models.CharField(
        max_length=150, blank=True, null=True, verbose_name=_("Last Name"))

    # Email required (NOT nullable)
    email = models.EmailField(
        # unique=True,
        blank=True, null=True, verbose_name=_("Email"))
    gender = models.CharField(max_length=10, choices=GENDER_CHOICES,
                              blank=True, null=True, verbose_name=_("Gender"))

    phone_number = PhoneNumberField(
        # unique=True,
        blank=True, null=True, verbose_name=_("Phone number"))

    date_of_birth = models.DateField(
        blank=True,
        null=True,
        verbose_name=_("Date of Birth"),
        help_text=_("Format: YYYY-MM-DD")
    )

    classroom = models.ForeignKey(
        "Classroom", on_delete=models.PROTECT, blank=True, null=True, related_name="student_profiles")

    card_account = models.OneToOneField(
        "cards.CardAccount", blank=True, null=True, editable=False, on_delete=models.CASCADE, related_name="student", verbose_name=_("Card account"))

    student_id = models.CharField(
        max_length=50, blank=True, null=True, db_index=True, editable=False, verbose_name=_("Student ID"))

    # Optional: parent email list for parent-student connectiion
    parent_email_list = models.CharField(
        max_length=500, blank=True, null=True, verbose_name=_("Parent email list"))

    # Optional: allergies for better UX
    allergies = models.CharField(
        max_length=500, blank=True, null=True, verbose_name=_("Allergies"))

    model_icon = 'fa-solid fa-user-graduate'

    class Meta:
        verbose_name = _("Student")
        verbose_name_plural = _("Students")

    @property
    def full_name(self):
        return f"{self.last_name} {self.first_name}"

    def __str__(self):
        return f"Student: {self.last_name} {self.first_name} ({self.classroom})"

    def card_account_number(self):
        return self.card_account.formatted_card_number


class EmployeeProfile(OrganizationScopedModel, ActivatableModel):
    """
    Extra company-specific fields for a cardholder whose holder_type = EMPLOYEE.
    """
    TENANT_FILTER = "organization"
    objects = TenantManager()

    organization = models.ForeignKey(Organization, on_delete=models.PROTECT,
                                     blank=True, null=True, related_name="employee_profiles")

    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
                                blank=True, null=True, related_name="employee_profile")

    card_account = models.OneToOneField(
        "cards.CardAccount", blank=True, null=True, editable=False, on_delete=models.CASCADE, related_name="employee", verbose_name=_("Card account"))

    # Enforce on user
    first_name = models.CharField(
        max_length=150, blank=True, null=True, verbose_name=_("First Name"))

    last_name = models.CharField(
        max_length=150, blank=True, null=True, verbose_name=_("Last Name"))

    # Email required (NOT nullable)
    email = models.EmailField(
        # unique=True,
        blank=True, null=True, verbose_name=_("Email"))
    gender = models.CharField(max_length=10, choices=GENDER_CHOICES,
                              blank=True, null=True, verbose_name=_("Gender"))

    phone_number = PhoneNumberField(
        # unique=True,
        blank=True, null=True, verbose_name=_("Phone number"))

    employee_id = models.CharField(
        max_length=50, blank=True, null=True, db_index=True, verbose_name=_("Employee ID"))
    department = models.CharField(
        max_length=80, blank=True, null=True, verbose_name=_("Department"))

    # Optional: allergies for better UX
    allergies = models.CharField(
        max_length=500, blank=True, null=True, verbose_name=_("Allergies"))

    model_icon = 'fa-solid fa-user-tie'

    class Meta:
        verbose_name = _("Employee")
        verbose_name_plural = _("Employees")

    @property
    def full_name(self):
        return f"{self.last_name} {self.first_name}"

    def __str__(self):
        return f"Employee: {self.last_name} {self.first_name} ({self.employee_id or 'no id'})"

    def card_account_number(self):
        if self.card_account:
            return self.card_account.formatted_card_number
        else:
            return 'No card account available'


class Classroom(OrganizationScopedModel):

    TENANT_FILTER = "organization"
    objects = TenantManager()

    class EducationLevel(models.TextChoices):
        PRESCHOOL = "preschool", _("Preschool")
        PRIMARY = "primary", _("Primary School")
        MIDDLE = "middle", _("Middle School")
        HIGH = "high", _("High School")
        DIPLOMA = "diploma", _("Diploma")

    education_level = models.CharField(
        max_length=20, choices=EducationLevel.choices,  verbose_name=_("Education Level"))

    name = models.CharField(max_length=255, verbose_name=_("Classroom Name"))
    description = models.TextField(
        blank=True, null=True, verbose_name=_("Description"))
    note = models.TextField(blank=True, null=True, verbose_name=_("Notes"))
    is_graduation_class = models.BooleanField(
        default=False, verbose_name=_("Is Graduation Class"))

    model_icon = 'fa-solid fa-chalkboard'

    class Meta:
        ordering = ('-created_at', 'education_level', 'name',)
        verbose_name = _("Classroom")
        verbose_name_plural = _("Classrooms")

    permissions = [

        ("manage_classroom", "Can manage all classrooms"),
        ("assign_class_manager", "Can assign class manager"),
    ]

    def __str__(self):
        return f"{self.name}"

    @property
    def class_size(self):
        return self.student_profiles.count()


class ParentAccountCredential(BaseModelAlt):

    parent = models.OneToOneField(
        ParentProfile,
        on_delete=models.CASCADE,
        related_name="account_credential",
        verbose_name=_("Parent"),
    )

    user = models.OneToOneField(
        CustomUser,
        on_delete=models.CASCADE,
        related_name="account_credential",
        blank=True,
        null=True,
        verbose_name=_("User"),
    )

    organization = models.ForeignKey(
        Organization,
        on_delete=models.CASCADE,
        related_name="parent_credentials",
        verbose_name=_("Organization"),
    )

    identifier = models.CharField(
        max_length=50,
        verbose_name=_("Identifier"),
    )

    password = models.CharField(
        max_length=100,
        verbose_name=_("Password"),
    )

    token = models.UUIDField(
        default=uuid.uuid4,
        unique=True,
        editable=False,
        verbose_name=_("Token"),
    )

    created_at = models.DateTimeField(
        auto_now_add=True,
        verbose_name=_("Created At"),
    )

    exported_at = models.DateTimeField(
        blank=True,
        null=True,
        verbose_name=_("Exported At"),
    )

    model_icon = 'fa-solid fa-key'

    class Meta:
        ordering = ["-created_at"]
        verbose_name = _("Parent Account Credential")
        verbose_name_plural = _("Parent Account Credentials")


class ParentChildConnection(OrganizationScopedModel):
    """
    A parent account that can connect multiple children.
    """
    TENANT_FILTER = "organization"
    objects = TenantManager()

    parent_email = models.EmailField(unique=True)

    model_icon = "fa-solid fa-user"

    class Meta:
        verbose_name = _("Parent-Child Connection")
        verbose_name_plural = _("Parent-Child Connections")

    def __str__(self):
        return f"ParentChildConnection #{self.id} ({self.parent_email})"

    @property
    def total_children(self):
        return self.items.count()


class ParentChildConnectionItem(BaseModel):
    """
    Represents a child associated with a parent (like SaleItem).
    """
    TENANT_FILTER = "parent_connection__organization"
    objects = TenantManager()

    parent_connection = models.ForeignKey(
        ParentChildConnection, on_delete=models.CASCADE, related_name="items"
    )
    card_number = models.CharField(max_length=20, unique=True)

    model_icon = "fa-solid fa-child"

    class Meta:
        verbose_name = _("Parent-Child Connection Item")
        verbose_name_plural = _("Parent-Child Connection Items")

    def __str__(self):
        return f"Card ({self.card_number})"


class StudentAccountCredential(BaseModelAlt):

    student = models.OneToOneField(
        StudentProfile,
        on_delete=models.CASCADE,
        related_name="account_credential",
        verbose_name=_("Student"),
    )

    user = models.OneToOneField(
        CustomUser,
        on_delete=models.CASCADE,
        related_name="student_account_credential",
        blank=True,
        null=True,
        verbose_name=_("User"),
    )

    organization = models.ForeignKey(
        Organization,
        on_delete=models.CASCADE,
        related_name="student_credentials",
        verbose_name=_("Organization"),
    )

    identifier = models.CharField(
        max_length=50,
        blank=True,
        verbose_name=_("Identifier"),
    )

    password = models.CharField(
        max_length=100,
        verbose_name=_("Password"),
    )

    token = models.UUIDField(
        default=uuid.uuid4,
        unique=True,
        editable=False,
        verbose_name=_("Token"),
    )

    created_at = models.DateTimeField(
        auto_now_add=True,
        verbose_name=_("Created At"),
    )

    exported_at = models.DateTimeField(
        blank=True,
        null=True,
        verbose_name=_("Exported At"),
    )

    model_icon = 'fa-solid fa-key'

    class Meta:
        ordering = ["-created_at"]
        verbose_name = _("Student Account Credential")
        verbose_name_plural = _("Student Account Credentials")
        

class EmployeeAccountCredential(BaseModelAlt):

    employee = models.OneToOneField(
        EmployeeProfile,
        on_delete=models.CASCADE,
        related_name="account_credential",
        verbose_name=_("Employee"),
    )

    user = models.OneToOneField(
        CustomUser,
        on_delete=models.CASCADE,
        related_name="employee_account_credential",
        blank=True,
        null=True,
        verbose_name=_("User"),
    )

    organization = models.ForeignKey(
        Organization,
        on_delete=models.CASCADE,
        related_name="employee_credentials",
        verbose_name=_("Organization"),
    )

    identifier = models.CharField(
        max_length=50,
        blank=True,
        verbose_name=_("Identifier"),
    )

    password = models.CharField(
        max_length=100,
        verbose_name=_("Password"),
    )

    token = models.UUIDField(
        default=uuid.uuid4,
        unique=True,
        editable=False,
        verbose_name=_("Token"),
    )

    created_at = models.DateTimeField(
        auto_now_add=True,
        verbose_name=_("Created At"),
    )

    exported_at = models.DateTimeField(
        blank=True,
        null=True,
        verbose_name=_("Exported At"),
    )

    model_icon = 'fa-solid fa-key'

    class Meta:
        ordering = ["-created_at"]
        verbose_name = _("Employee Account Credential")
        verbose_name_plural = _("Employee Account Credentials")
    
