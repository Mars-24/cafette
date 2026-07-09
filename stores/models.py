from django.core.validators import MinValueValidator
from django.contrib.postgres.fields import JSONField  # For Postgres only
from decimal import Decimal
from django.db.models import F
from django.db import models, transaction
from django.conf import settings
import re
from django.core.exceptions import ValidationError
from django.utils import timezone
from django.db import models
from django.utils.translation import gettext_lazy as _
from base.models import ActivatableModel, ArchivableModel, OrganizationScopedModel
from cafette.tenant import TenantManager
from cards.utils import sync_sale_transaction


# -------------------------------
# Store
# -------------------------------
class Store(OrganizationScopedModel):
    TENANT_FILTER = "organization"
    objects = TenantManager()

    name = models.CharField(max_length=120, verbose_name=_("Store name"))
    address = models.CharField(
        max_length=255, blank=True, null=True, verbose_name=_("Address"))

    model_icon = 'fa-solid fa-store'

    class Meta:
        verbose_name = _("Store")
        verbose_name_plural = _("Stores")

    def __str__(self):
        return f"{self.organization.name} - {self.name}"


# -------------------------------
# Product Categorization
# -------------------------------
class ProductCategory(ActivatableModel):
    name = models.CharField(max_length=100, unique=True,
                            verbose_name=_("Category Name"))
    description = models.TextField(
        blank=True, null=True, verbose_name=_("Description"))

    model_icon = "fa-solid fa-tag"

    class Meta:
        verbose_name = _("Product Category")
        verbose_name_plural = _("Product Categories")

    def __str__(self):
        return self.name


class ProductSubcategory(ActivatableModel):
    category = models.ForeignKey(
        ProductCategory, on_delete=models.PROTECT, related_name="product_subcategories")
    name = models.CharField(max_length=100, verbose_name=_("Subcategory Name"))

    model_icon = "fa-solid fa-tags"

    class Meta:
        verbose_name = _("Product Subcategory")
        verbose_name_plural = _("Product Subcategories")
        unique_together = ("category", "name")

    def __str__(self):
        return f"{self.category.name} -> {self.name}"


# -------------------------------
# Product and Stock
# -------------------------------
class Product(ActivatableModel, OrganizationScopedModel):
    TENANT_FILTER = "organization"
    objects = TenantManager()

    # category = models.ForeignKey(
    #     ProductSubcategory, blank=True, null=True, on_delete=models.PROTECT, related_name="products")
    subcategory = models.ForeignKey(
        ProductSubcategory, on_delete=models.PROTECT, related_name="products")
    brand = models.CharField(max_length=50, blank=True,
                             null=True, verbose_name=_("Product Brand"))
    name = models.CharField(max_length=150, verbose_name=_("Product Name"))
    code_name = models.CharField(
        max_length=10, blank=True, null=True, verbose_name=_("Code Name"))
    description = models.TextField(
        blank=True, null=True, verbose_name=_("Product Description"))
    price = models.DecimalField(
        max_digits=12, decimal_places=2, verbose_name=_("Unit Price"))
    cost = models.DecimalField(
        max_digits=12, decimal_places=2, blank=True, null=True, verbose_name=_("Unit Cost"))
    is_active = models.BooleanField(default=True, verbose_name=_("Active"))
    is_reservable = models.BooleanField(default=False, verbose_name=_("Reservable"))
    image = models.ImageField(upload_to="products/images/",
                              blank=True, null=True, verbose_name=_("Product Image"))
    min_stock_threshold = models.PositiveSmallIntegerField(
        default=5, verbose_name=_("Minimum Stock Threshold"))

    max_stock_threshold = models.PositiveSmallIntegerField(
        default=13, verbose_name=_("Maximum Stock Threshold"))

    model_icon = "fa-solid fa-box"

    class Meta:
        ordering = ('name',)
        verbose_name = _("Product")
        verbose_name_plural = _("Products")
        unique_together = ("subcategory", "name")

    def __str__(self):
        return f"{self.subcategory.name} -> {self.name}"

    def _get_initials(self, text, limit=None):
        """
        Returns uppercase initials of words.
        limit = number of words to use (optional)
        """
        words = re.findall(r'\b\w+', text)
        if limit:
            words = words[:limit]
        return ''.join(word[0].upper() for word in words if word)

    def generate_code_name(self):
        category_initial = self._get_initials(
            self.subcategory.category.name, limit=1
        )

        subcategory_initial = self._get_initials(
            self.subcategory.name, limit=1
        )

        product_initials = self._get_initials(
            self.name, limit=2
        )

        return f"{category_initial}{subcategory_initial}/{product_initials}"

    def save(self, *args, **kwargs):
        if not self.code_name:
            self.code_name = self.generate_code_name()

        super().save(*args, **kwargs)


class ProductStock(OrganizationScopedModel):
    TENANT_FILTER = "product__organization"
    objects = TenantManager()

    product = models.ForeignKey(
        Product, on_delete=models.PROTECT, related_name="stocks", editable=False)

    quantity = models.DecimalField(
        max_digits=12, decimal_places=2, default=0, editable=False)

    # Nullable override fields
    price = models.DecimalField(
        max_digits=12, decimal_places=2, blank=True, null=True)

    cost = models.DecimalField(
        max_digits=12, decimal_places=2, blank=True, null=True)

    model_icon = "fa-solid fa-boxes-stacked"

    class Meta:
        unique_together = ("organization", "product")
        verbose_name = "Product Stock"
        verbose_name_plural = "Product Stocks"

    def __str__(self):
        return f"{self.product.name} Stock"

    # -----------------------------
    # Business Logic
    # -----------------------------

    @property
    def is_available(self):
        return self.quantity > 0

    @property
    def image(self):
        return self.product.image

    @property
    def product_name(self):
        return self.product.name

    @property
    def product_categorization(self):
        return f"{self.product.subcategory.category.name} -> {self.product.subcategory.name}"

    @property
    def effective_price(self):
        """
        Always returns a valid Decimal.
        Never returns None.
        """
        if self.price is not None:
            return self.price
        if self.product.price is not None:
            return self.product.price
        return Decimal("0.00")

    @property
    def effective_cost(self):
        """
        Always returns a valid Decimal.
        Never returns None.
        """
        if self.cost is not None:
            return self.cost
        if self.product.cost is not None:
            return self.product.cost
        return Decimal("0.00")

    # -----------------------------
    # Optional: Safety Validation
    # -----------------------------

    def clean(self):
        if self.quantity is not None and self.quantity < 0:
            raise ValidationError("Stock quantity cannot be negative.")


# -------------------------------
# Product Sale
# -------------------------------
class Sale(ArchivableModel):
    TENANT_FILTER = "card_account__organization"
    objects = TenantManager()

    STATUS_CHOICES = [
        ("pending", _("Pending")),
        ("completed", _("Completed")),
        ("refunded", _("Refunded")),
        ("cancelled", _("Cancelled")),
    ]

    status = models.CharField(
        max_length=20,
        choices=STATUS_CHOICES,
        default="completed",
        blank=True, null=True,
        verbose_name=_("Sale Status")
    )
    store = models.ForeignKey(
        "Store", on_delete=models.PROTECT, blank=True, null=True, related_name="sales")
    vendor = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="sales")
    card_account = models.ForeignKey(
        "cards.CardAccount", on_delete=models.CASCADE, related_name="sales")
    total_amount = models.DecimalField(
        max_digits=12, decimal_places=2, default=0)
    created_at = models.DateTimeField(default=timezone.now)
    notes = models.TextField(blank=True, null=True)
    canceled_at = models.DateTimeField(
        blank=True,
        null=True,
        verbose_name=_("Canceled At"),
    )
    # TODO change to fk on user and call it cancelled_by
    canceled_by_name = models.CharField(
        max_length=255,
        blank=True,
        default='',
        verbose_name=_("Canceled By"),
    )

    model_icon = "fa-solid fa-cart-shopping"

    class Meta:
        verbose_name = _("Sale")
        verbose_name_plural = _("Sales")

    @property
    def total_items(self):
        return self.items.count()
    
    @property
    def is_via_reservation(self):
        return hasattr(self, "reservation")

    @property
    def is_canceled(self):
        """Vente annulée : statut cancelled, puis rétrocompat notes / transaction."""
        from .sale_status import (
            sale_notes_indicate_canceled,
            sale_status_is_canceled,
        )

        if sale_status_is_canceled(self.status):
            return True
        if sale_notes_indicate_canceled(self.notes):
            return True
        try:
            from cards.models import CardTransaction
            cancel_reference = f"CANCEL-SALE-{self.id}"
            return CardTransaction.objects.filter(
                reference=cancel_reference,
                transaction_type=CardTransaction.TransactionType.CREDIT,
            ).exists()
        except Exception:
            return False

    def __str__(self):
        return f"Sale #{self.id} by {self.vendor}"

    def recalculate_total(self):

        total = sum(item.total_price for item in self.items.all())

        if self.total_amount != total:
            self.total_amount = total
            self.save(update_fields=["total_amount"])

            sync_sale_transaction(self)

    @property
    def get_items_summary(self):
        return " | ".join(
            f"{item.product_stock.product.name} x{item.quantity} @ {item.unit_price:.2f} = {item.total_price:.2f}"
            for item in self.items.all()
        )


class SaleItem(ArchivableModel):
    TENANT_FILTER = "sale__card_account__organization"
    objects = TenantManager()

    sale = models.ForeignKey(
        Sale, on_delete=models.CASCADE, related_name="items")

    product_stock = models.ForeignKey(
        ProductStock, null=True, on_delete=models.CASCADE, related_name="sale_items")

    quantity = models.PositiveIntegerField(
        default=1, verbose_name=_("Quantity"))
    unit_price = models.DecimalField(
        max_digits=12, decimal_places=2, verbose_name=_("Unit price"))
    total_price = models.DecimalField(
        max_digits=12, decimal_places=2, verbose_name=_("Total price"))

    model_icon = "fa-solid fa-box"

    def save(self, *args, **kwargs):
        if self.product_stock is None:
            raise ValueError("SaleItem must have a ProductStock assigned.")
        if self.unit_price is None:
            raise ValueError(f"Unit price not set for {self.product_stock}")

        # Use the effective_price fallback to avoid None errors
        self.unit_price = self.product_stock.effective_price
        self.total_price = self.unit_price * self.quantity
        super().save(*args, **kwargs)

    class Meta:
        verbose_name = _("Sale Item")
        verbose_name_plural = _("Sale Items")

    def __str__(self):
        return f"{self.quantity} x {self.product_stock.product.name}"


class Reservation(ArchivableModel):
    TENANT_FILTER = "card_account__organization"
    objects = TenantManager()

    STATUS_CHOICES = [
        ("pending", _("Pending")),
        ("completed", _("Completed")),
        ("cancelled", _("Cancelled")),
    ]

    status = models.CharField(
        max_length=20,
        choices=STATUS_CHOICES,
        default="pending",
        verbose_name=_("Status")
    )

    store = models.ForeignKey(
        "Store",
        blank=True,
        null=True,
        on_delete=models.PROTECT,
        related_name="reservations",
        verbose_name=_("Store")
    )

    card_account = models.ForeignKey(
        "cards.CardAccount",
        on_delete=models.CASCADE,
        related_name="reservations",
        verbose_name=_("Card account")
    )

    reserved_for = models.DateTimeField(
        verbose_name=_("Reserved for"),
        help_text=_(
            "Date and time when the reservation is expected to be completed")
    )

    notes = models.TextField(
        blank=True,
        null=True,
        verbose_name=_("Notes")
    )

    total_amount = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=0,
        verbose_name=_("Total amount")
    )

    sale = models.OneToOneField(
        "Sale",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="reservation",
        verbose_name=_("Generated sale"),
        help_text=_("Sale created when this reservation is completed")
    )

    model_icon = "fa-solid fa-calendar-check"

    class Meta:
        verbose_name = _("Reservation")
        verbose_name_plural = _("Reservations")
        ordering = ["-created_at"]

    def __str__(self):
        return f"Reservation #{self.id} ({self.get_status_display()})"

    @property
    def get_items_summary(self):
        return " | ".join(
            f"{item.product_stock.product.name} x{item.quantity} @ {item.unit_price:.2f} = {item.total_price:.2f}"
            for item in self.items.all()
        )


class ReservationItem(ArchivableModel):
    TENANT_FILTER = "reservation__card_account__organization"
    objects = TenantManager()

    reservation = models.ForeignKey(
        Reservation,
        on_delete=models.CASCADE,
        related_name="items",
        verbose_name=_("Reservation")
    )

    product_stock = models.ForeignKey(
        ProductStock,
        on_delete=models.CASCADE,
        related_name="reservation_items",
        verbose_name=_("Product stock")
    )

    quantity = models.PositiveIntegerField(
        default=1,
        verbose_name=_("Quantity")
    )

    unit_price = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        verbose_name=_("Unit price")
    )

    total_price = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        verbose_name=_("Total price")
    )

    model_icon = "fa-solid fa-box"

    class Meta:
        verbose_name = _("Reservation item")
        verbose_name_plural = _("Reservation items")

    def save(self, *args, **kwargs):
        if self.product_stock is None:
            raise ValueError(
                _("Reservation item must have a product stock assigned."))

        self.unit_price = self.product_stock.effective_price
        self.total_price = self.unit_price * self.quantity

        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.quantity} × {self.product_stock.product.name}"


# -------------------------------
# Store Purchase
# -------------------------------
class Purchase(ArchivableModel, OrganizationScopedModel):
    """
    Represents a generic purchase record.
    Items are stored as a JSON list of dicts with:
    - name: str
    - quantity: decimal
    - unit: str (optional)
    - unit_price: decimal
    - total_price: decimal (computed)

    total_amount is automatically calculated on save.
    """

    TENANT_FILTER = "organization"
    objects = TenantManager()

    organization = models.ForeignKey(
        "organizations.Organization", null=True, blank=True, on_delete=models.PROTECT, related_name="purchases", verbose_name=_("Organization"))

    STATUS_CHOICES = [
        ("pending", _("Pending")),
        ("received", _("Received")),
        ("canceled", _("Canceled")),
    ]

    # Items purchased (generic)
    items = models.JSONField(
        default=list,
        blank=True,
        help_text=_(
            "List of purchased items. "
            "Each item is a dict with keys: name, quantity, unit, unit_price (optional)"
        ),
        verbose_name=_("Purchased Items"))
    total_amount = models.DecimalField(max_digits=12, decimal_places=2, default=0, verbose_name=_(
        "Total Amount"), help_text=_("Total cost of all items in this purchase."), validators=[MinValueValidator(0)],)

    status = models.CharField(
        max_length=12, choices=STATUS_CHOICES, default="pending", verbose_name=_("Status"))

    received_at = models.DateTimeField(null=True, blank=True, verbose_name=_(
        "Received At"), help_text=_("Timestamp when stock was physically received"))

    notes = models.TextField(blank=True, null=True,
                             verbose_name=_("Notes / Reference"))

    model_icon = "fa-solid fa-dolly"

    class Meta:
        ordering = ("-created_at",)
        verbose_name = "Purchase"
        verbose_name_plural = "Purchases"

    def calculate_totals(self):
        """
        Compute total_price for each item and total_amount for the purchase.
        """
        total = Decimal("0.00")
        for item in self.items:
            quantity = Decimal(str(item.get("quantity", 0)))
            unit_price = Decimal(str(item.get("unit_price", 0)))
            item_total = quantity * unit_price
            item["total_price"] = float(item_total)
            total += item_total
        self.total_amount = total

    def save(self, *args, **kwargs):
        self.calculate_totals()
        super().save(*args, **kwargs)

    def __str__(self):
        # return f"Purchase #{self.pk} ({self.status}) - {self.total_amount} USD"
        return f"Purchase #{self.id} ({self.status})"

    @property
    def is_received(self):
        return self.status == "received"


# -------------------------------
# Inventory Movement
# -------------------------------
class InventoryMovement(ArchivableModel, OrganizationScopedModel):
    """
    Represents a batch of inventory movements (entries or exits) applied immediately.
    """
    TENANT_FILTER = "organization"
    objects = TenantManager()

    store = models.ForeignKey("Store", on_delete=models.PROTECT,
                              blank=True, null=True, related_name="inventory_movements")
    reference = models.CharField(
        max_length=64, blank=True, null=True, verbose_name=_("External Reference"))

    MOVEMENT_TYPE_CHOICES = [
        ("entry", _("Entry")),
        ("exit", _("Exit")),
    ]

    movement_type = models.CharField(
        max_length=5, choices=MOVEMENT_TYPE_CHOICES, verbose_name=_("Movement Type"))

    created_by = models.ForeignKey("accounts.CustomUser", on_delete=models.SET_NULL, null=True,
                                   blank=True, related_name="created_inventory_movements", verbose_name=_("Created By"))
    reason = models.CharField(
        max_length=512, verbose_name=_("Reason / Comment"))

    comment = models.TextField(
        blank=True, null=True, verbose_name=_("General Comments"))

    created_at = models.DateTimeField(
        auto_now_add=True, verbose_name=_("Created At"))

    model_icon = "fa-solid fa-up-down"

    class Meta:
        verbose_name = _("Inventory Movement")
        verbose_name_plural = _("Inventory Movements")
        ordering = ("-created_at",)

    def __str__(self):
        return f"{self.get_movement_type_display()} Batch #{self.id}"


class InventoryMovementItem(ArchivableModel):
    """
    Represents a single product movement in a batch.
    """
    TENANT_FILTER = "inventory_movement__organization"
    objects = TenantManager()

    inventory_movement = models.ForeignKey(
        InventoryMovement, on_delete=models.CASCADE, related_name="items", verbose_name=_("Inventory Movement Batch"))

    product_stock = models.ForeignKey(
        ProductStock, null=True, on_delete=models.CASCADE, related_name="movement_items", verbose_name=_("Product Stock"))

    quantity = models.PositiveIntegerField(verbose_name=_("Quantity"))

    comment = models.CharField(
        max_length=255, blank=True, null=True, verbose_name=_("Comment"))

    model_icon = "fa-solid fa-cube"

    class Meta:
        verbose_name = _("Inventory Movement Item")
        verbose_name_plural = _("Inventory Movement Items")
        constraints = [
            models.UniqueConstraint(
                fields=["inventory_movement", "product_stock"],
                name="unique_product_per_inventory_movement_batch",
            )
        ]

    def __str__(self):
        return f"{self.product_stock.product.name} | Qty: {self.quantity}"

    def save(self, *args, **kwargs):
        with transaction.atomic():
            is_new = self._state.adding
            super().save(*args, **kwargs)

            if is_new:
                stock = ProductStock.objects.select_for_update().get(
                    pk=self.product_stock.pk
                )

                if self.inventory_movement.movement_type == "exit":
                    if stock.quantity < self.quantity:
                        raise ValueError(
                            f"Not enough stock for {stock.product.name}."
                        )
                    stock.quantity -= self.quantity
                else:
                    stock.quantity += self.quantity

                stock.save(update_fields=["quantity"])


# -------------------------------
# Inventory Audit
# -------------------------------
class InventoryAudit(ArchivableModel, OrganizationScopedModel):
    """
    Represents a full inventory audit session.

    Audits OBSERVE stock state.
    Stock adjustments must be applied explicitly.
    """

    TENANT_FILTER = "organization"
    objects = TenantManager()

    store = models.ForeignKey("Store", on_delete=models.PROTECT,
                              blank=True, null=True, related_name="inventory_audits")

    INVENTORY_STATUS_CHOICES = [
        ("pending", _("Pending")),
        ("in_progress", _("In Progress")),
        ("validated", _("Validated")),
        ("unvalidated", _("Unvalidated")),
    ]

    status = models.CharField(max_length=12, choices=INVENTORY_STATUS_CHOICES,
                              default="pending", verbose_name=_("Status"))

    created_by = models.ForeignKey("accounts.CustomUser", on_delete=models.SET_NULL, null=True,
                                   blank=True, related_name="created_inventory_audits", verbose_name=_("Created By"))

    validated_by = models.ForeignKey("accounts.CustomUser", on_delete=models.SET_NULL, null=True,
                                     blank=True, related_name="validated_inventory_audits", verbose_name=_("Validated By"))

    validated_at = models.DateTimeField(
        null=True, blank=True, verbose_name=_("Validated At"))

    reason = models.CharField(max_length=512, verbose_name=_("Audit Reason"))

    comment = models.TextField(
        blank=True, null=True, verbose_name=_("General Comments"))

    stock_snapshot_at = models.DateTimeField(default=timezone.now, verbose_name=_(
        "Stock Snapshot Time"), help_text=_("Time at which expected quantities were captured."))

    model_icon = "fa-solid fa-clipboard-check"

    class Meta:
        ordering = ("-created_at",)
        verbose_name = _("Inventory Audit")
        verbose_name_plural = _("Inventory Audits")
        permissions = [
            ("import_inventoryaudit", "Can import inventory audits"),
            ("export_inventoryaudit", "Can export inventory audits"),
            ("manage_inventoryaudit", "Can manage all inventory audits"),
        ]

    def __str__(self):
        return f"Inventory Audit #{self.id} ({self.status})"

    # -----------------------------------------------------
    # VALIDATION RULES
    # -----------------------------------------------------

    def clean(self):
        super().clean()

        # If audit is marked as validated, enforce rules
        if self.status == "validated":

            if not self.validated_by:
                raise ValidationError(
                    _("A validated audit must have a validator.")
                )

            if self.items.exclude(discrepancy=0).exists():
                raise ValidationError(
                    _("This audit cannot be validated because there are unresolved discrepancies.")
                )

    # -----------------------------------------------------
    # STOCK ADJUSTMENT
    # -----------------------------------------------------

    def apply_adjustments(self):
        """
        Applies stock corrections for all items with discrepancies.
        Must be called explicitly before validation if discrepancies exist.
        """
        with transaction.atomic():
            for item in self.items.select_related("product_stock"):
                if item.discrepancy != 0:
                    ProductStock.objects.filter(
                        pk=item.product_stock.pk
                    ).update(
                        quantity=F("quantity") + item.discrepancy
                    )

    # -----------------------------------------------------
    # VALIDATION ACTION
    # -----------------------------------------------------

    def validate_audit(self, user):
        """
        Validates the audit.
        Audit cannot be validated if discrepancies exist.
        """

        if self.items.exclude(discrepancy=0).exists():
            raise ValidationError(
                _("Cannot validate audit with unresolved discrepancies.")
            )

        self.status = "validated"
        self.validated_by = user
        self.validated_at = timezone.now()

        self.save(update_fields=[
            "status",
            "validated_by",
            "validated_at",
            "updated_at",
        ])


class InventoryAuditItem(ArchivableModel):
    """
    Represents the audit result for a single stock item within an audit.
    """
    TENANT_FILTER = "inventory_audit__organization"
    objects = TenantManager()

    inventory_audit = models.ForeignKey(
        InventoryAudit, on_delete=models.CASCADE, related_name="items", verbose_name=_("Inventory Audit"))

    product_stock = models.ForeignKey(ProductStock, null=True, on_delete=models.CASCADE,
                                      related_name="inventory_audit_items", verbose_name=_("Product Stock"))

    quantity_expected = models.PositiveIntegerField(
        default=0, verbose_name=_("Expected Quantity"))

    quantity_found = models.PositiveIntegerField(
        default=0, verbose_name=_("Found Quantity"))

    discrepancy = models.IntegerField(editable=False, verbose_name=_(
        "Discrepancy"), help_text=_("Found − Expected"))

    comment = models.CharField(
        max_length=255, blank=True, null=True, verbose_name=_("Comment"))

    model_icon = "fa-solid fa-cube"

    class Meta:
        ordering = ("product_stock__product__name",)
        verbose_name = _("Inventory Audit Item")
        verbose_name_plural = _("Inventory Audit Items")
        constraints = [
            models.UniqueConstraint(
                fields=["inventory_audit", "product_stock"],
                name="unique_productstock_per_inventory_audit",
            )
        ]
        permissions = [
            ("import_inventoryaudititem", "Can import inventory audit items"),
            ("export_inventoryaudititem", "Can export inventory audit items"),
            ("manage_inventoryaudititem", "Can manage all inventory audit items"),
        ]

    def __str__(self):
        return (
            f"{self.product_stock.product.name} | "
            f"Expected: {self.quantity_expected}, "
            f"Found: {self.quantity_found}"
        )

    def clean(self):
        if self.quantity_found < 0:
            raise ValidationError(_("Physical quantity cannot be negative."))

    def save(self, *args, **kwargs):
        # Auto-fill expected quantity on create
        if not self.pk:
            self.quantity_expected = self.product_stock.quantity

        self.discrepancy = self.quantity_found - self.quantity_expected
        super().save(*args, **kwargs)


# -------------------------------
# Cash Closing
# -------------------------------
class CashClosing(ArchivableModel, OrganizationScopedModel):
    """
    End-of-day cash count for a store, broken down by notes and coins.
    """
    TENANT_FILTER = "organization"
    objects = TenantManager()
    closing_date = models.DateField(default=timezone.localdate, verbose_name=_("Date of Activity"),
                                    help_text="The date for which this cash closing applies."
                                    )
    initiator = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL,
                                  blank=True, null=True, related_name='cash_closings_initiated')
    validator = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL,
                                  blank=True, null=True, related_name='cash_closings_validated')

    balance_expected = models.BigIntegerField(
        default=0, editable=False, verbose_name=_("Expected Balance"))
    balance_counted = models.BigIntegerField(
        default=0, verbose_name=_("Counted Balance"))
    difference = models.BigIntegerField(
        default=0, verbose_name=_("Difference"))

    comment = models.TextField(blank=True, null=True)

    model_icon = "fa-solid fa-cash-register"

    class Meta:
        ordering = ['-closing_date']
        verbose_name = "Cash Closing"
        verbose_name_plural = "Cash Closings"

    def __str__(self):
        return f"{self.organization} | {self.closing_date} | Δ {self.difference}"

    def save(self, *args, **kwargs):
        # Sum total from items if present
        if hasattr(self, "items"):
            self.balance_counted = sum(
                item.total_amount for item in self.items.all())
        self.difference = self.balance_counted - (self.balance_expected or 0)
        super().save(*args, **kwargs)


class CashClosingItem(ArchivableModel):
    """
    Represents a count of a specific note or coin denomination.
    """
    TENANT_FILTER = "cash_closing__organization"
    objects = TenantManager()

    FCFA_DENOMINATIONS = [
        (10000, "10 000 FCFA"),
        (5000,  "5 000 FCFA"),
        (2000,  "2 000 FCFA"),
        (1000,  "1 000 FCFA"),
        (500,   "500 FCFA"),
        (250,   "250 FCFA"),
        (100,   "100 FCFA"),
        (200,   "200 FCFA"),
        (50,    "50 FCFA"),
        (25,    "25 FCFA"),
        (10,    "10 FCFA"),
        (5,     "5 FCFA"),
        (1,     "1 FCFA"),
    ]

    cash_closing = models.ForeignKey(
        CashClosing,
        on_delete=models.CASCADE,
        related_name="items")
    denomination = models.PositiveIntegerField(
        choices=FCFA_DENOMINATIONS,
        verbose_name=_("Denomination (FCFA)"))
    count = models.PositiveIntegerField(default=0)
    total_amount = models.BigIntegerField(default=0, editable=False)

    model_icon = "fa-solid fa-money-bills"

    class Meta:
        ordering = ['denomination']
        verbose_name = "Cash Closing Item"
        verbose_name_plural = "Cash Closing Items"
        constraints = [
            models.UniqueConstraint(
                fields=["cash_closing", "denomination"],
                name="unique_denomination_per_closure"
            )
        ]

    def save(self, *args, **kwargs):
        self.total_amount = self.denomination * self.count
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.count} x {self.get_denomination_display()} = {self.total_amount}"
