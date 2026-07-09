from .models import Product, ProductStock, InventoryMovement, InventoryMovementItem, Sale
from django.db import transaction


def create_product_stock(default_quantity=0):
    """
    Ensures every product has a Stock object.
    If a stock already exists for a product, it is skipped.
    """
    products = Product._base_manager.all()
    print(products)
    created_count = 0

    with transaction.atomic():
        for product in products:
            if not product.stocks.exists():
                ProductStock.objects.create(
                    organization=product.organization,
                    product=product,
                    quantity=default_quantity
                )
                created_count += 1

    print(
        f"Stock entries created for {created_count} products (default quantity={default_quantity})")


def attach_organization_to_existing_movements(default_org):
    """
    Assigns the given organization to all InventoryMovement objects
    that currently have no organization (organization is NULL).

    Args:
        default_org: Organization instance to assign
    """
    qs = InventoryMovement._base_manager.filter(organization__isnull=True)

    if not qs.exists():
        print("No InventoryMovement objects need updating.")
        return

    print(f"Found {qs.count()} InventoryMovement objects without organization.")

    with transaction.atomic():
        for obj in qs:
            obj.organization = default_org
            obj.save(update_fields=["organization"])
            print(
                f"Updated InventoryMovement {obj.pk} -> org {default_org.pk}")

    print("All missing organizations have been assigned.")


def bulk_increase_stock(quantity, organization, user=None, store=None, reason="Bulk stock increase"):
    """
    Increase stock for all active products by a given quantity using an InventoryMovement batch.
    """

    if quantity <= 0:
        raise ValueError("Quantity must be greater than 0")

    with transaction.atomic():

        movement = InventoryMovement.objects.create(
            organization=organization,
            store=store,
            movement_type="entry",
            created_by=user,
            reason=reason,
            comment=f"Bulk stock increase of {quantity} units for all active products"
        )

        product_stocks = ProductStock.objects.filter(
            organization=organization,
            product__is_active=True,
        ).select_related("product")

        items = []

        for stock in product_stocks:
            items.append(
                InventoryMovementItem(
                    inventory_movement=movement,
                    product_stock=stock,
                    quantity=quantity
                )
            )

        InventoryMovementItem.objects.bulk_create(items)

    return movement



from datetime import timedelta

def get_items_signature(sale):
    return sorted([
        (item.product_stock_id, item.quantity, float(item.unit_price))
        for item in sale.items.all()
    ])


def delete_duplicate_sales_ultra_safe(seconds=5, dry_run=True):
    qs = Sale._base_manager.prefetch_related("items").order_by(
        "card_account", "vendor", "store", "total_amount", "created_at"
    )

    total_deleted = 0
    seen = []

    for sale in qs:
        sale_signature = get_items_signature(sale)
        sale_summary = sale.get_items_summary

        is_duplicate = False

        for prev, prev_sig, prev_summary in seen:
            if (
                sale.card_account_id == prev.card_account_id and
                sale.vendor_id == prev.vendor_id and
                sale.store_id == prev.store_id and
                sale.total_amount == prev.total_amount and
                sale.notes == prev.notes and
                sale_signature == prev_sig and
                sale_summary == prev_summary and
                abs((sale.created_at - prev.created_at).total_seconds()) <= seconds
            ):
                if sale.is_canceled:
                    continue

                # 🔍 Log before action
                print(f"[DUPLICATE] {sale.id} == {prev.id}")

                if not dry_run:
                    sale.delete()  
                    # or 
                    # sale.hard_delete()
                    total_deleted += 1

                is_duplicate = True
                break

        if not is_duplicate:
            seen.append((sale, sale_signature, sale_summary))

    return total_deleted


