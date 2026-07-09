from django.utils.translation import gettext_lazy as _
from django.contrib import admin
from .models import *
from django.contrib.admin import SimpleListFilter, RelatedOnlyFieldListFilter


@admin.register(Store)
class StoreAdmin(admin.ModelAdmin):
    search_fields = [
        "organization__name",
        "name",
    ]

    list_filter = [
        # "organization",
    ]

    list_display = [
        # "organization",
        "name",
        "address",
    ]


@admin.register(ProductCategory)
class ProductCategoryAdmin(admin.ModelAdmin):
    search_fields = [
        "name",
        "description",
    ]

    list_filter = [
        "is_active",
    ]

    list_display = [
        "name",
        "is_active",
    ]


@admin.register(ProductSubcategory)
class ProductSubcategoryAdmin(admin.ModelAdmin):
    search_fields = [
        "name",
        "category__name",
    ]

    list_filter = [
        "category",
        "is_active",
    ]

    list_display = [
        "category",
        "name",
        "is_active",
    ]


class ProductCategoryFilter(admin.SimpleListFilter):
    title = "Category"
    parameter_name = "category"  # must be a simple GET key

    def lookups(self, request, model_admin):
        # Only include categories that have products
        categories = ProductCategory.objects.filter(
            product_subcategories__products__isnull=False
        ).distinct()
        return [(c.id, c.name) for c in categories]

    def queryset(self, request, queryset):
        if self.value():  # value comes from GET
            # Filter Product → Subcategory → Category
            return queryset.filter(subcategory__category_id=self.value())
        return queryset


@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):
    search_fields = [
        "name",
        "brand",
        "code_name",
        "description",
        "organization__name",
        "subcategory__name",
        "subcategory__category__name",
    ]

    list_filter = [
        # "organization",
        "subcategory__category",
        "subcategory",
        "is_active",
    ]

    list_display = [
        # "image",
        "name",
        "code_name",
        "subcategory",
        # "cost",
        "price",
        "is_active",
    ]


@admin.register(ProductStock)
class ProductStockAdmin(admin.ModelAdmin):
    # Search by related product fields
    search_fields = [
        "product__name",
        "product__brand",
        "product__code_name",
        "product__description",
        "product__organization__name",
        "product__subcategory__name",
        "product__subcategory__category__name",
    ]

    # Filters in the sidebar
    list_filter = [
        "product__organization",
        "product__subcategory__category",
        "product__subcategory",
        "product__is_active",
    ]

    # Columns to display in the changelist
    list_display = [
        "image",
        "product_name",
        "product_categorization",
        "quantity",
        # "cost",
        "price",
        # "get_progress",
    ]

    # Optional: make quantity, cost, price read-only in admin
    readonly_fields = [
        "quantity",
        "cost",
        "price",
    ]

    list_display_image_fields = {"image"}


@admin.register(Sale)
class SaleAdmin(admin.ModelAdmin):
    search_fields = [
        # "id",
        "vendor__username",
        "vendor__first_name",
        "vendor__last_name",
        "card_account__card_number",
        "card_account__holder_first_name",
        "card_account__holder_last_name",
        "notes",
    ]

    list_filter = [
        "vendor",
        "card_account",
        "created_at",
        "status",
    ]

    list_display = [
        "created_at",
        "vendor",
        "card_account",
        "total_items",
        "total_amount",
        "status",
    ]


@admin.register(SaleItem)
class SaleItemAdmin(admin.ModelAdmin):
    search_fields = [
        "sale__id",
        "product_stock__product__name",
        "product_stock__product__brand",
        "sale__card_account__card_number",
        "sale__vendor__username",
    ]

    list_filter = [
        "sale__card_account__organization",
        "product_stock",
    ]

    list_display = [
        "sale",
        "product_stock",
        "quantity",
        "unit_price",
        "total_price",
    ]


class ReservationItemInline(admin.TabularInline):
    model = ReservationItem
    extra = 0

    fields = [
        "product_stock",
        "quantity",
        "unit_price",
        "total_price",
    ]

    readonly_fields = [
        "unit_price",
        "total_price",
    ]


@admin.register(Reservation)
class ReservationAdmin(admin.ModelAdmin):
    search_fields = [
        "id",
        "card_account__card_number",
        "card_account__holder_first_name",
        "card_account__holder_last_name",
        "notes",
        "sale__id",
    ]

    list_filter = [
        "status",
        "store",
        "reserved_for",
        "created_at",
    ]

    list_display = [
        "created_at",
        "card_account",
        # "store",
        "reserved_for",
        "get_items_summary",
        "total_amount",
        "status",
    ]

    readonly_fields = [
        "total_amount",
        "created_at",
        "updated_at",
    ]

    inlines = [ReservationItemInline]

    def total_items(self, obj):
        return sum(item.quantity for item in obj.items.all())

    total_items.short_description = _("Total items")


@admin.register(ReservationItem)
class ReservationItemAdmin(admin.ModelAdmin):
    search_fields = [
        "reservation__id",
        "product_stock__product__name",
    ]

    list_filter = [
        "reservation__status",
        "created_at",
    ]

    list_display = [
        "reservation",
        "product_stock",
        "quantity",
        "unit_price",
        "total_price",
    ]


# @admin.register(Purchase)
# class PurchaseAdmin(admin.ModelAdmin):
#     search_fields = [
    # "id",
#         "supplier__username",
#         "supplier__first_name",
#         "supplier__last_name",
#         "notes",
#     ]

#     list_filter = [
    # "organization",
#         "supplier",
#         "status",
#         "created_at",
#         "received_at",
#     ]

#     list_display = [
    # "id",
#         "supplier",
    # "organization",
#         "total_amount",
#         "status",
#         "received_at",
#         "created_at",
#     ]

@admin.register(InventoryMovement)
class InventoryMovementAdmin(admin.ModelAdmin):
    search_fields = [
        "reference",
        "reason",
        "comment",
        "organization__name",
    ]

    list_filter = [
        "movement_type",
        "store",
        "created_at",
        "created_by",
    ]

    list_display = [
        "created_at",
        "created_by",
        "movement_type",
        # "store",
    ]


@admin.register(InventoryMovementItem)
class InventoryMovementItemAdmin(admin.ModelAdmin):
    search_fields = [
        "inventory_movement__id",
        "product_stock__product__name",
        "product_stock__product__brand",
        "product_stock__product__code_name",
        "comment",
        "inventory_movement__organization__name",
    ]

    list_filter = [
        "inventory_movement__organization",
        "inventory_movement",
        "product_stock",
        "created_at",
    ]

    list_display = [
        "inventory_movement",
        "product_stock",
        "quantity",
        "comment",
    ]


@admin.register(InventoryAudit)
class InventoryAuditAdmin(admin.ModelAdmin):
    search_fields = [
        # "id",
        "reason",
        "comment",
        "organization__name",
        "validated_by__username",
        "validated_by__first_name",
        "validated_by__last_name",
    ]

    list_filter = [
        # "organization",
        "status",
        "stock_snapshot_at",
        "created_at",
        "created_by",
        "validated_at",
    ]

    list_display = [
        # "id",
        # "organization",
        "status",
        "stock_snapshot_at",
        "validated_by",
        "validated_at",
        "created_at",
        "created_by",
    ]


@admin.register(InventoryAuditItem)
class InventoryAuditItemAdmin(admin.ModelAdmin):
    search_fields = [
        "inventory_audit__id",
        "product_stock__product__name",
        "product_stock__product__brand",
        "product_stock__product__code_name",
        "comment",
        "inventory_audit__organization__name",
    ]

    list_filter = [
        "inventory_audit__organization",
        "inventory_audit",
        "product_stock",
        "created_at",
    ]

    list_display = [
        "inventory_audit",
        "product_stock",
        "quantity_expected",
        "quantity_found",
        "discrepancy",
        "comment",
    ]


@admin.register(CashClosing)
class CashClosingAdmin(admin.ModelAdmin):
    search_fields = [
        # "id",
        "comment",
        "organization__name",
        "initiator__username",
        "initiator__first_name",
        "initiator__last_name",
        "validator__username",
        "validator__first_name",
        "validator__last_name",
    ]

    list_filter = [
        "organization",
        "closing_date",
        "created_at",
        "validator",
    ]

    list_display = [
        # "organization",
        "closing_date",
        # "created_at",
        "balance_expected",
        "balance_counted",
        "difference",
        "initiator",
        "validator",
    ]


@admin.register(CashClosingItem)
class CashClosingItemAdmin(admin.ModelAdmin):
    search_fields = [
        "cash_closing__id",
        "denomination",
        "cash_closing__organization__name",
    ]

    list_filter = [
        "cash_closing__organization",
        "cash_closing",
        "denomination",
    ]

    list_display = [
        "cash_closing",
        "denomination",
        "count",
        "total_amount",
    ]
