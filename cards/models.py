from django.conf import settings
from django.core.validators import MinValueValidator, RegexValidator
from django.db import IntegrityError, models, transaction
from django.utils import timezone
from django.utils.translation import gettext_lazy as _
from cryptography.fernet import Fernet
import secrets
import qrcode
from base.models import ActivatableModel, ArchivableModel, BaseModel, OrganizationScopedModel
from cafette.tenant import TenantManager
from django.core.exceptions import ValidationError
from phonenumber_field.modelfields import PhoneNumberField
from django.db.models import Sum
from django.db.models import F

# --------------------------------------
# App-wide Fernet key (store securely!)
# --------------------------------------
QR_FERNET_KEY = settings.QR_FERNET_KEY.encode()
qr_fernet = Fernet(QR_FERNET_KEY)


class CardAccount(ActivatableModel, OrganizationScopedModel):
    """
    Physical card, holder identity, balance, and QR reference.
    QR codes are end-to-end encrypted: only the app can decrypt.
    """
    TENANT_FILTER = "organization"
    objects = TenantManager()

    class HolderType(models.TextChoices):
        STUDENT = "student", _("Student")
        EMPLOYEE = "employee", _("Employee")
        OTHER = "other", _("Other")

    class Status(models.TextChoices):
        UNASSIGNED = "unassigned", _("Unassigned")
        ACTIVE = "active", _("Active")
        DEACTIVATED = "deactivated", _("Deactivated")
        REPRINT = "reprint", _("Reprint")

    # -------------------------
    # Ownership / scope
    # -------------------------
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True,
                             blank=True, related_name="card_accounts", verbose_name=_("Cardholder User Account"))

    # Card identity -------------------------
    card_number = models.CharField(
        max_length=12, unique=True, verbose_name=_("Card Number"))
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.UNASSIGNED, db_index=True, verbose_name=_("Status")
                              )
    holder_type = models.CharField(max_length=20, choices=HolderType.choices, default=HolderType.STUDENT, db_index=True, verbose_name=_("Cardholder Type")
                                   )
    # Holder identity -------------------------
    holder_first_name = models.CharField(
        max_length=100, verbose_name=_("First Name"))
    holder_last_name = models.CharField(
        max_length=100, verbose_name=_("Last Name"))
    holder_phone_number = PhoneNumberField(
        blank=True, null=True, verbose_name=_("Phone number"))
    # Balance -------------------------
    balance = models.IntegerField(
        default=0,  editable=True, verbose_name=_("Balance (FCFA)"))
    # Daily Limit -------------------------
    daily_limit = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        null=True,
        blank=True,
        verbose_name=_("Daily expenditure limit (FCFA)"),
        help_text=_("Leave empty for no limit")
    )

    # Secure QR reference --------------------+-----
    qr_hash = models.CharField(max_length=64, unique=True, blank=True, editable=True, db_index=True, verbose_name=_(
        "QR Hash"), help_text=_("Public token stored in the QR (safe to scan)."))

    qr_version = models.PositiveSmallIntegerField(
        default=1, verbose_name=_("QR Version"))
    qr_rotated_at = models.DateTimeField(
        blank=True, null=True, verbose_name=_("QR Rotated At"))

    # Deactivation bookkeeping -------------------------
    deactivated_at = models.DateTimeField(
        blank=True, null=True, verbose_name=_("Deactivated At"))
    deactivation_reason = models.CharField(
        max_length=255, blank=True, null=True, verbose_name=_("Deactivation Reason"))

    # PDF file field -------------------------
    card_file = models.FileField(upload_to='cards/card_files/',
                                 blank=True, null=True, verbose_name=_("Printable Card File"))

    model_icon = "fa-solid fa-credit-card"

    class Meta:
        ordering = ['card_number']
        verbose_name = _("Card Account")
        verbose_name_plural = _("Card Accounts")
        indexes = [
            models.Index(fields=["organization", "status"]),
            models.Index(fields=["organization", "holder_type"]),
            models.Index(fields=["card_number"]),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=["organization", "user"],
                name="unique_org_user"
            )
        ]

    def __str__(self):
        return f"{self.card_number} - {self.organization} - {self.status}"

    def _generate_qr_hash(self) -> str:
        return secrets.token_urlsafe(16)  # ~22 chars, JS-friendly

    @property
    def is_overdrawn(self):
        return self.balance < 0

    @classmethod
    def pseudo_filters(cls):
        return {
            "is_overdrawn": {
                "type": "boolean",
                "verbose": _("Overdrawn Cards"),
                "choices": [("1", "Yes"), ("0", "No")],
                "queryset_fn": lambda qs, val: qs.filter(balance__lt=0)
                if val in {"1", "true", "on"} else qs.filter(balance__gte=0),
            }
        }

    @property
    def full_name(self):
        return f'{self.holder_last_name} {self.holder_first_name}'

    @property
    def formatted_card_number(self):
        """
        Display format: PREFIX-TYPE-SERIAL
        Example: CLREL00001 → CLR-EL-00001
        """
        raw = self.card_number

        prefix = raw[:-7]          # everything before type+serial
        type_code = raw[-7:-5]     # 2 letters
        serial = raw[-5:]          # last 5 digits

        return f"{prefix}-{type_code}-{serial}"

    # -------------------------
    # QR Handling
    # -------------------------
    def ensure_qr(self, rotate: bool = False):
        """
        Ensures we have:
        - qr_hash: short token shown in QR (public)
        - qr_secret: encrypted payload stored in DB (private)
        """
        if rotate or not self.qr_hash:
            self.qr_version = (self.qr_version or 0) + 1
            self.qr_rotated_at = timezone.now()

            self.qr_hash = secrets.token_urlsafe(16)

            self.save(update_fields=[
                "qr_hash",
                "qr_version",
                "qr_rotated_at",
                "updated_at"
            ])

        return self.qr_hash

    def generate_qr_payload(self) -> str:
        """
        Generate encrypted payload for QR. Only the app can decrypt this.
        """
        if not self.pk:
            raise ValueError(
                "Cannot generate payload before CardAccount is saved.")
        payload = f"{self.pk}:{self.qr_version}:{self.organization_id}".encode()
        return qr_fernet.encrypt(payload).decode()

    def get_qr_base64(self, fill_color="#5a2d0c", back_color="#ffffff"):
        """
        Returns a base64 PNG QR image with encrypted payload.
        fill_color: color of the "dots" (default white)
        back_color: background color (default primary blue)
        """
        import qrcode
        from io import BytesIO
        import base64
        from qrcode.constants import ERROR_CORRECT_M

        # ensure saved QR hash exists
        if not self.qr_hash:
            self.save(update_fields=["qr_hash", "updated_at"])

        qr = qrcode.QRCode(
            version=None,
            error_correction=ERROR_CORRECT_M,
            box_size=12,
            border=4,
        )
        qr.add_data(self.qr_hash)
        qr.make(fit=True)

        img = qr.make_image(fill_color=fill_color, back_color=back_color)
        buffer = BytesIO()
        img.save(buffer, format="PNG")
        return "data:image/png;base64," + base64.b64encode(buffer.getvalue()).decode()

    def rotate_qr(self):        
        self.qr_version = (self.qr_version or 0) + 1
        self.qr_rotated_at = timezone.now()
        self.qr_hash = self._generate_qr_hash()

        # Reactivate card
        self.status = self.Status.ACTIVE
        self.is_active = True

        self.save(
            update_fields=[
                "qr_hash",
                "qr_version",
                "qr_rotated_at",
                "status",
                "is_active",
                "updated_at",
            ]
        )

    def related_profile(self):
        if self.holder_type == "student":
            holder_profile = self.student
        elif self.holder_type == "employee":
            holder_profile = self.employee
        return holder_profile


class CardSnapshot(ArchivableModel, OrganizationScopedModel):

    class Status(models.TextChoices):
        UNASSIGNED = "unassigned", _("Unassigned")
        ACTIVE = "active", _("Active")
        DEACTIVATED = "deactivated", _("Deactivated")

    card_account = models.ForeignKey(
        CardAccount, on_delete=models.CASCADE,
        related_name="snapshots", verbose_name=_("Card Account")
    )
    credits = models.IntegerField(verbose_name=_("Total Credits (FCFA)"))
    debits = models.IntegerField(verbose_name=_("Total Debits (FCFA)"))
    balance = models.IntegerField(verbose_name=_("Total Balance (FCFA)"))
    timestamp = models.DateTimeField(verbose_name=_("Date & Time"))
    card_status = models.CharField(
        max_length=20, choices=Status.choices,
        blank=True, null=True, db_index=True, verbose_name=_("Status")
    )

    model_icon = "fa-solid fa-camera"

    def save(self, *args, **kwargs):
        # Only set card_status if this is a new object
        if not self.pk and not self.card_status:
            # keep current value (or set default if needed)
            self.card_status = self.card_status
        super().save(*args, **kwargs)


class CardRecharge(ArchivableModel):
    TENANT_FILTER = "card_account__organization"
    objects = TenantManager()

    class PaymentMethod(models.TextChoices):
        CASH = "cash", _("Cash")
        MOBILE = "mobile", _("Mobile Payment")

    STATUS_CHOICES = [
        ("pending", _("Pending")),
        ("failed", _("Failed")),
        # ("declined", _("Declined")),
        ("cancelled", _("Cancelled")),
        ("expired", _("Expired")),
        ("refunded", _("Refunded")),
        ("completed", _("Completed")),
    ]

    card_account = models.ForeignKey(
        'CardAccount',
        on_delete=models.CASCADE,
        related_name="recharges",
        verbose_name=_("Card Account")
    )
    amount = models.PositiveIntegerField(
        validators=[MinValueValidator(1)],
        verbose_name=_("Amount")
    )
    original_amount = models.PositiveIntegerField(
        null=True, blank=True,
        verbose_name=_("Original Amount"),
        help_text=_("Montant d'origine avant modification (défini à la création)")
    )
    payment_method = models.CharField(
        max_length=20,
        choices=PaymentMethod.choices,
        verbose_name=_("Payment Method")
    )
    payment_operator = models.CharField(
        max_length=20,
        blank=True,
        null=True,
    )
    payment_phone_number = models.CharField(
        max_length=20,
        blank=True,
        null=True,
        verbose_name=_("Phone Number used for Payment")
    )
    payment_datetime = models.DateTimeField(
        blank=True,
        null=True,
        verbose_name=_("Payment Date and Time")
    )
    reference = models.CharField(
        max_length=64,
        blank=True,
        null=True,
        verbose_name=_("External Reference / Transaction ID")
    )
    status = models.CharField(
        max_length=20,
        choices=STATUS_CHOICES,
        default="pending",
        verbose_name=_("Recharge Status")
    )
    initiated_by = models.CharField(
        max_length=20,
        choices=[
            ("cardholder", "Cardholder"),
            ("parent", "Parent"),
            ("other", "Other")
        ],
        editable=False
    )
    
    # Track if transaction was created (idempotency)
    transaction_created = models.BooleanField(default=False)
    
    # In CardRecharge model
    balance_credited_at = models.DateTimeField(null=True, blank=True)

    notes = models.TextField(blank=True, null=True)

    model_icon = "fa-solid fa-circle-dollar-to-slot"

    def save(self, *args, **kwargs):
        # Cache old status BEFORE any changes for signal transition detection
        if self.pk:
            try:
                old_instance = CardRecharge._base_manager.get(pk=self.pk)
                self._old_status = old_instance.status
            except CardRecharge.DoesNotExist:
                self._old_status = None
        else:
            self._old_status = None

        # Set original_amount if never set (new creation or pre-migration record)
        if self.original_amount is None:
            self.original_amount = self.amount

        # CASH payments are instantly completed
        if self.payment_method == self.PaymentMethod.CASH:
            self.status = "completed"

        # Automatically set initiated_by
        if self.created_by == self.card_account.user:
            self.initiated_by = "cardholder"
        elif (
            self.created_by 
            and self.created_by.pk in self.card_account.parents.values_list("user", flat=True)
        ):
            self.initiated_by = "parent"
        else:
            self.initiated_by = "other"

        super().save(*args, **kwargs)

    def external_reference_id(self):
        """
        Returns the correct identifier for verifying the payment:
        - v2: internal identifier from RechargeReference
        - fallback: use reference (v1 tx_reference)
        """
        recharge_ref = getattr(self, "recharge_reference", None)
        if recharge_ref:
            return recharge_ref.reference
        return self.reference

    @property
    def child_name(self):
        """Return the name of the child (student) for this card account"""
        if hasattr(self.card_account, 'student') and self.card_account.student:
            student = self.card_account.student
            return f"{student.first_name} {student.last_name}"
        return self.card_account.full_name

    @property
    def amount_formatted(self):
        """Return the amount with FCFA currency"""
        return f"{self.amount} FCFA"

    class Meta:
        ordering = ["-created_at"]
        verbose_name = _("Card Recharge")
        verbose_name_plural = _("Card Recharges")

    def __str__(self):
        return f"{self.amount} via {self.payment_method} on {self.card_account.card_number}"


class CardDebit(ArchivableModel):
    """
    Represents a debit from a CardAccount, tied to a specific CardRecharge via UUID.
    Ensures the debit cannot exceed the linked recharge amount.
    """
    TENANT_FILTER = "card_account__organization"
    objects = TenantManager()

    card_account = models.ForeignKey(
        'CardAccount',
        on_delete=models.CASCADE,
        related_name="debits",
        verbose_name=_("Card Account")
    )

    amount = models.PositiveIntegerField(
        validators=[MinValueValidator(1)],
        verbose_name=_("Amount")
    )

    reason = models.CharField(
        max_length=255,
        blank=True,
        verbose_name=_("Reason (optional)")
    )

    reference = models.UUIDField(
        blank=True,
        null=True,
        verbose_name=_("Reference (CardRecharge UUID)"),
        help_text=_("Must link to an existing CardRecharge UUID")
    )

    model_icon = "fa-solid fa-square-minus"

    class Meta:
        ordering = ["-created_at"]
        verbose_name = _("Card Debit")
        verbose_name_plural = _("Card Debits")

    def __str__(self):
        return f"-{self.amount} from {self.card_account.card_number}"

    @property
    def amount_formatted(self):
        """Return the amount with FCFA currency."""
        return f"{self.amount} FCFA"

    def clean(self):
        """Ensure the reference exists and does not allow overdraft."""
        if not self.reference:
            raise ValidationError(_("Reference is required."))

        from base.models import CardRecharge  # adjust import path as needed

        try:
            recharge = CardRecharge.objects.get(uuid=self.reference)
        except CardRecharge.DoesNotExist:
            raise ValidationError(
                _("Reference must point to an existing CardRecharge UUID.")
            )

        if self.amount > recharge.amount:
            raise ValidationError(
                _("Debit amount cannot exceed the linked recharge amount.")
            )


class RechargeReference(ArchivableModel):
    TENANT_FILTER = "card_recharge__card_account__organization"
    objects = TenantManager()

    """
    Tracks a unique external reference for PayGate transactions.
    Resolves webhooks to the correct CardRecharge.
    """
    reference = models.CharField(max_length=50, unique=True)
    card_recharge = models.OneToOneField(
        "CardRecharge",
        on_delete=models.CASCADE,
        related_name="recharge_reference"
    )

    class Meta:
        ordering = ('-created_at',)
        verbose_name = _("Card Recharge Reference")
        verbose_name_plural = _("Card Recharge References")

    def __str__(self):
        return f"{self.reference} → {self.card_recharge}"


class CardPurchase(ArchivableModel):
    TENANT_FILTER = "sale__card_account__organization"
    objects = TenantManager()

    sale = models.OneToOneField(
        "stores.Sale",
        blank=True, null=True,
        on_delete=models.CASCADE,
        related_name="card_purchase"
    )

    notes = models.TextField(blank=True, null=True)

    model_icon = "fa-solid fa-credit-card"

    class Meta:
        verbose_name = _("Card Purchase")
        verbose_name_plural = _("Card Purchases")

    def __str__(self):
        return f"Card Purchase for Sale #{self.sale.id}"

    @property
    def store(self):
        return self.sale.store

    @property
    def vendor(self):
        return self.sale.vendor

    @property
    def card_account(self):
        return self.sale.card_account

    @property
    def total_amount(self):
        return self.sale.total_amount

    @property
    def total_items(self):
        """Retourne le nombre total d'articles dans l'achat"""
        return self.items.count()

    def get_total_amount_display(self):
        """Retourne le montant total formaté avec la devise"""
        return f"{self.total_amount} FCFA" if self.total_amount else "0 FCFA"

    @property
    def child_name(self):
        """Return the name of the child (student) for this card account"""
        card_acc = self.card_account
        if card_acc and hasattr(card_acc, 'student') and card_acc.student:
            student = card_acc.student
            return f"{student.first_name} {student.last_name}"
        return card_acc.full_name if card_acc else ""

    @property
    def total_amount_formatted(self):
        """Return the total amount with FCFA currency"""
        return f"{self.total_amount} FCFA" if self.total_amount else "0 FCFA"


class CardPurchaseItem(ArchivableModel):
    TENANT_FILTER = "purchase__sale__card_account__organization"
    objects = TenantManager()

    purchase = models.ForeignKey(
        CardPurchase,
        blank=True, null=True,
        on_delete=models.CASCADE,
        related_name="items"
    )

    sale_item = models.OneToOneField(
        "stores.SaleItem",
        blank=True, null=True,
        on_delete=models.CASCADE,
        related_name="card_purchase_item"
    )

    model_icon = "fa-solid fa-box"

    class Meta:
        verbose_name = _("Card Purchase Item")
        verbose_name_plural = _("Card Purchase Items")

    def __str__(self):
        return f"{self.sale_item.quantity} x {self.sale_item.product_stock.product.name}"

    @property
    def quantity(self):
        return self.sale_item.quantity

    @property
    def unit_price(self):
        return self.sale_item.unit_price

    @property
    def total_price(self):
        return self.sale_item.total_price

    @property
    def product_name(self):
        return self.sale_item.product_stock.product.name if self.sale_item and self.sale_item.product_stock else ""

    @property
    def product(self):
        return self.sale_item.product_stock.product if self.sale_item and self.sale_item.product_stock else None


class CardTransaction(BaseModel):
    TENANT_FILTER = "card_account__organization"
    objects = TenantManager()

    class TransactionType(models.TextChoices):
        CREDIT = "credit", _("Credit")
        DEBIT = "debit", _("Debit")

    card_account = models.ForeignKey(
        CardAccount, on_delete=models.CASCADE, related_name="transactions", verbose_name=_("Card Account"))
    transaction_type = models.CharField(
        max_length=10, choices=TransactionType.choices, verbose_name=_("Transaction Type"))
    amount = models.PositiveIntegerField(
        validators=[MinValueValidator(1)], verbose_name=_("Amount"))
    description = models.CharField(
        max_length=255, blank=True, null=True, verbose_name=_("Description"))

    # Optional reference ID (e.g., external payment ref)
    reference = models.CharField(
        max_length=64, blank=True, null=True, verbose_name=_("External Reference"))

    model_icon = "fa-solid fa-money-bill-transfer"

    class Meta:
        ordering = ["-created_at"]
        verbose_name = _("Card Transaction")
        verbose_name_plural = _("Card Transactions")

    def __str__(self):
        return f"{self.transaction_type.upper()} {self.amount} on {self.card_account.card_number}"
