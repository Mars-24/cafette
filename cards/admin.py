from django.contrib import admin
from .models import *
from django.utils.translation import gettext_lazy as _


admin.site.register(RechargeReference)

@admin.register(CardAccount)
class CardAccountAdmin(admin.ModelAdmin):
    search_fields = [
        "card_number",
        "qr_hash",
        "holder_first_name",
        "holder_last_name",
        "holder_phone_number",
        "organization__name",
        "organization__slug",
        "user__username",
        "user__first_name",
        "user__last_name",
        "user__email",
        "user__phone_number",
    ]

    list_filter = [
        # "organization",
        "status",
        "is_active",
        "holder_type",
        "qr_version",
        "qr_rotated_at",
        # "deactivated_at",
    ]

    list_display = [
        "card_number",
        # "organization",
        "holder_type",
        "holder_last_name",
        "holder_first_name",
        # "holder_phone_number",
        "related_profile",
        "balance",
        # "user",
        "status",
        # "is_active",
    ]


@admin.register(CardTransaction)
class CardTransactionAdmin(admin.ModelAdmin):
    search_fields = [
        "card_account__card_number",
        "card_account__holder_first_name",
        "card_account__holder_last_name",
        "reference",
        "description",
        "card_account__organization__name",
    ]

    list_filter = [
        "card_account",
        "transaction_type",
        "created_at",
    ]

    list_display = [
        "created_at",
        "card_account",
        "transaction_type",
        "amount",
        "reference",
        "description",
    ]


@admin.register(CardRecharge)
class CardRechargeAdmin(admin.ModelAdmin):

    search_fields = [
        "card_account__card_number",
        "card_account__holder_first_name",
        "card_account__holder_last_name",
        "reference",
        "card_account__organization__name",
        "created_by__username",
        "created_by__first_name",
        "created_by__last_name",
    ]

    list_filter = [
        "card_account",
        "payment_method",
        "status",
        "initiated_by",
        "created_by",
        "created_at",
    ]

    list_display = [
        "created_by",
        "created_at",
        "card_account",
        "amount",
        "payment_method",
        "status",
    ]


@admin.register(CardPurchase)
class CardPurchaseAdmin(admin.ModelAdmin):

    search_fields = (
        "sale__id",
        "sale__store__name",
        "sale__vendor__username",
        "sale__card_account__account_number",
    )

    list_display = (
        # "sale_id",
        "created_at",
        "vendor",
        # "store",
        "card_account",
        "total_amount",
        "total_items",
    )

    list_filter = (
        "sale__store",
        "sale__vendor",
        "sale__card_account",
        "sale__created_at",
    )

    readonly_fields = (
        "sale",
        "created_at",
        "vendor",
        "store",
        "card_account",
        "total_amount",
        "total_items",
    )

    fieldsets = (
        (_("Card Purchase Information"), {
            "fields": (
                "sale",
                "store",
                "vendor",
                "card_account",
                "total_amount",
                "total_items",
                "notes",
            )
        }),
        (_("Metadata"), {
            "fields": ("created_at",)
        }),
    )

    def sale_id(self, obj):
        return obj.sale.id
    sale_id.short_description = _("Sale ID")

    def created_at(self, obj):
        return obj.sale.created_at
    created_at.short_description = _("Created At")

    def vendor(self, obj):
        return obj.sale.vendor
    vendor.short_description = _("Vendor")

    def store(self, obj):
        return obj.sale.store
    store.short_description = _("Store")

    def card_account(self, obj):
        return obj.sale.card_account
    card_account.short_description = _("Card Account")

    def total_amount(self, obj):
        return obj.sale.total_amount
    total_amount.short_description = _("Total Amount")

    def total_items(self, obj):
        return obj.sale.items.count()
    total_items.short_description = _("Total Items")


@admin.register(CardDebit)
class CardDebitAdmin(admin.ModelAdmin):

    search_fields = [
        "card_account__card_number",
        "card_account__holder_first_name",
        "card_account__holder_last_name",
        "reference",
        "reason",
        "card_account__organization__name",
        "created_by__username",
        "created_by__first_name",
        "created_by__last_name",
    ]

    list_filter = [
        "card_account",
        "created_by",
        "created_at",
    ]

    list_display = [
        "created_at",
        "card_account",
        "amount",
        "reason",
        "reference",
        "created_by",
    ]

    readonly_fields = [
        "created_at",
        "updated_at",
        "created_by",
    ]

    def save_model(self, request, obj, form, change):
        if not obj.pk:
            obj.created_by = request.user
        super().save_model(request, obj, form, change)

    def has_change_permission(self, request, obj=None):
        # Prevent editing after creation
        if obj is not None:
            return False
        return super().has_change_permission(request, obj)

    def has_delete_permission(self, request, obj=None):
        # Strongly recommended: no deletion
        return False


@admin.register(CardSnapshot)
class CardSnapshotAdmin(admin.ModelAdmin):

    list_display = (
        "timestamp",
        "card_account",
        # "credits",
        # "debits",
        "balance",
        "card_status",
    )

    list_filter = (
        "card_account__organization",
        "timestamp",
        "created_at",
        "card_status",
    )

    search_fields = (
        "card_account__account_number",
        "card_account__full_name",
    )

    readonly_fields = (
        "card_account",
        "credits",
        "debits",
        "balance",
        "timestamp",
    )

    fieldsets = (
        (_("Card Snapshot Information"), {
            "fields": (
                "card_account",
                "credits",
                "debits",
                "balance",
                "timestamp",
            )
        }),
    )