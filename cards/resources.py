from import_export import fields
from import_export import resources, fields
from import_export.widgets import ForeignKeyWidget
from django.contrib.auth import get_user_model
from django.utils.translation import gettext_lazy as _
from base.resources import BaseResource
from .models import (
    CardAccount,
    CardSnapshot,
    CardRecharge,
    CardPurchase,
    CardPurchaseItem,
    CardTransaction,
)

User = get_user_model()


# -------------------------------
# CardAccount Resource
# -------------------------------
class CardAccountResource(BaseResource):

    user = fields.Field(
        column_name="user_email",
        attribute="user",
        widget=ForeignKeyWidget(User, "email"),
    )

    class Meta(BaseResource.Meta):
        model = CardAccount

        # card_number is already unique in your model
        import_id_fields = ("card_number",)

        fields = (
            # "organization",
            "id",
            "created_at",
            "created_by",

            "card_number",
            "status",
            "holder_type",

            "holder_first_name",
            "holder_last_name",
            "holder_phone_number",

            "user",

            "balance",

            "qr_hash",
            "qr_version",
            "qr_rotated_at",

            "deactivated_at",
            "deactivation_reason",

            "card_file",
        )

        export_order = fields
        skip_unchanged = True
        report_skipped = True


# -------------------------------
# CardRecharge Resource
# -------------------------------
class CardRechargeResource(BaseResource):

    created_by = fields.Field(
        column_name=_("Created By"),
        attribute="created_by",
    )

    created_at = fields.Field(
        column_name=_("Created At"),
        attribute="created_at",
    )

    card_account = fields.Field(
        column_name=_("Card Number"),
        attribute="card_account",
        widget=ForeignKeyWidget(CardAccount, "card_number"),
    )

    def dehydrate_created_by(self, obj):
        user = obj.created_by
        if not user:
            return ""

        full_name = f"{user.first_name} {user.last_name}".strip()
        email = user.email

        if full_name:
            return f"{full_name} ({email})"
        return email

    class Meta(BaseResource.Meta):
        model = CardRecharge
        import_id_fields = ("id",)
        fields = (
            "id",
            "created_at",
            "created_by",
            "card_account",
            "amount",
            "payment_method",
            "reference",
            "status",
        )
        export_order = fields

    def dehydrate_created_by(self, obj):
        if obj.created_by:
            return f"{obj.created_by.username} ({obj.created_by.email})"
        return ""

    def dehydrate_created_at(self, obj):
        if obj.created_at:
            return obj.created_at.strftime("%Y-%m-%d %H:%M:%S")
        return ""


# -------------------------------
# CardPurchase Resource
# -------------------------------
class CardPurchaseResource(BaseResource):

    card_account = fields.Field(
        column_name=_("Card Number"),
        attribute="card_account",
        widget=ForeignKeyWidget(CardAccount, "card_number"),
    )

    vendor = fields.Field(
        column_name=_("Vendor Email"),
        attribute="vendor",
        widget=ForeignKeyWidget(User, "email"),
    )

    class Meta(BaseResource.Meta):
        model = CardPurchase
        import_id_fields = ("id",)
        fields = (
            "id",
            "created_at",
            "created_by",
            "card_account",
            "vendor",
            "store",
            "total_amount",
            "notes",
        )
        export_order = fields


# -------------------------------
# CardPurchaseItem Resource
# -------------------------------
class CardPurchaseItemResource(BaseResource):

    purchase = fields.Field(
        column_name=_("Purchase ID"),
        attribute="purchase",
        widget=ForeignKeyWidget(CardPurchase, "id"),
    )

    product_stock = fields.Field(
        column_name=_("Product Stock ID"),
        attribute="product_stock",
        widget=ForeignKeyWidget("stores.ProductStock", "id"),
    )

    class Meta(BaseResource.Meta):
        model = CardPurchaseItem
        import_id_fields = ("id",)
        fields = (
            "id",
            "created_at",
            "created_by",
            "purchase",
            "product_stock",
            "quantity",
        )
        export_order = fields


# -------------------------------
# CardTransaction Resource
# -------------------------------
class CardTransactionResource(BaseResource):

    card_account = fields.Field(
        column_name=_("Card Number"),
        attribute="card_account",
        widget=ForeignKeyWidget(CardAccount, "card_number"),
    )

    class Meta(BaseResource.Meta):
        model = CardTransaction
        import_id_fields = ("id",)
        fields = (
            "id",
            "created_at",
            "created_by",
            "card_account",
            "transaction_type",
            "amount",
            "description",
            "reference",
        )
        export_order = fields


# -------------------------------
# CardSnapshot Resource
# -------------------------------
class CardSnapshotResource(resources.ModelResource):
    card_account = fields.Field(
        column_name="Card Number",
        attribute="card_account",
        widget=ForeignKeyWidget(CardAccount, "card_number"),
    )

    status = fields.Field(
        column_name="Status",
        attribute="status",
    )

    class Meta:
        model = CardSnapshot
        import_id_fields = ("id",)
        fields = (
            "id",
            "card_account",
            "credits",
            "debits",
            "balance",
            "timestamp",
            "status",
        )
        export_order = (
            "id",
            "card_account",
            "credits",
            "debits",
            "balance",
            "timestamp",
            "status",
        )
