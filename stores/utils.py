from django.utils import timezone
from datetime import datetime
from decimal import Decimal

from cards.models import CardAccount
from .models import *
from utils import get_clean_csv_reader


def import_products_from_csv(
    file,
    organization=None,
    request=None,
    initial_stock_quantity=0,
    **kwargs
):
    created_count = 0

    for row in get_clean_csv_reader(file):

        category_name = (row.get("category_name") or "").strip()
        subcategory_name = (row.get("subcategory_name") or "").strip()
        product_name = (row.get("product_name") or "").strip()

        if not category_name or not subcategory_name or not product_name:
            continue

        # CATEGORY
        category, _ = ProductCategory.objects.get_or_create(
            name=category_name,
            defaults={"is_active": True}
        )

        # SUBCATEGORY
        subcategory, _ = ProductSubcategory.objects.get_or_create(
            category=category,
            name=subcategory_name,
            defaults={"is_active": True}
        )

        # ACTIVE FLAG
        is_active_raw = (row.get("is_active") or "O").strip().upper()
        is_active = is_active_raw in ["O", "YES", "TRUE", "1"]

        # PRICE
        try:
            price = Decimal((row.get("price") or "0").strip())
        except Exception:
            price = Decimal("0.00")

        # PRODUCT
        product, created = Product.objects.get_or_create(
            organization=organization,
            subcategory=subcategory,
            name=product_name,
            defaults={
                "price": price,
                "is_active": is_active
            }
        )

        if not created:
            product.price = price
            product.is_active = is_active
            product.save(update_fields=["price", "is_active", "updated_at"])

        # OPTIONAL STOCK
        # ProductStock.objects.update_or_create(
        #     organization=organization,
        #     product=product,
        #     defaults={
        #         "price": price,
        #         "quantity": initial_stock_quantity
        #     }
        # )

        if created:
            created_count += 1

    return created_count


def create_inventory_movements_from_csv(
    file,
    organization=None,
    movement_type="entry",
    reason="Inventory Movement",
    created_by=None,
    request=None,
    **kwargs
):
    created_count = 0
    inventory_movement = None

    # ✅ fallback to request.user
    if not created_by and request:
        created_by = request.user

    for row in get_clean_csv_reader(file):

        product_name = (row.get("product_name") or "").strip()
        if not product_name:
            continue

        product = Product.objects.filter(
            name=product_name,
            organization=organization
        ).first()

        if not product:
            continue

        product_stock, _ = ProductStock.objects.get_or_create(
            product=product,
            organization=organization,
            defaults={"quantity": 0}
        )

        # Create batch once
        if not inventory_movement:
            inventory_movement = InventoryMovement.objects.create(
                organization=organization,
                movement_type=movement_type,
                reason=reason,
                created_by=created_by,
            )

        try:
            quantity = int(row.get("quantity") or 0)
        except Exception:
            continue

        if quantity <= 0:
            continue

        InventoryMovementItem.objects.create(
            inventory_movement=inventory_movement,
            product_stock=product_stock,
            quantity=quantity,
            comment=row.get("comment", "")
        )

        # STOCK UPDATE
        with transaction.atomic():
            if movement_type == "exit":
                if product_stock.quantity < quantity:
                    raise ValueError(
                        f"Not enough stock for {product.name}. Available: {product_stock.quantity}"
                    )
                product_stock.quantity -= quantity
            else:
                product_stock.quantity += quantity

            product_stock.save(update_fields=["quantity"])

        created_count += 1

    return created_count


def import_sales_from_csv(
    file,
    organization=None,
    request=None,
    store=None,
    notes_default="",
    **kwargs
):
    created_count = 0

    if not request:
        raise ValueError("Request is required to assign vendor")

    for row in get_clean_csv_reader(file):

        # CARD
        card_number = row.get("card_account")
        if not card_number:
            continue

        card = CardAccount.objects.filter(card_number=card_number).first()
        if not card:
            continue

        # DATE
        try:
            created_at = datetime.strptime(row.get("created_at"), "%d/%m/%Y")
            created_at = timezone.make_aware(created_at)
        except Exception:
            continue

        # AMOUNT
        try:
            total_amount = Decimal(row.get("total_amount") or "0.00")
        except Exception:
            total_amount = Decimal("0.00")

        # SALE
        sale = Sale.objects.create(
            created_at=created_at,
            card_account=card,
            vendor=request.user,   # ✅ always correct now
            store=store,
            total_amount=total_amount,
            notes=row.get("notes") or notes_default
        )

        # PRODUCT
        product_name = row.get("items")
        if not product_name:
            sale.delete()
            continue

        product_stock = ProductStock.objects.filter(
            product__name=product_name,
            organization=card.organization
        ).first()

        if not product_stock:
            sale.delete()
            continue

        # QUANTITY FIX ✅
        try:
            quantity = int(row.get("quantity") or 1)
        except Exception:
            quantity = 1

        SaleItem.objects.create(
            sale=sale,
            product_stock=product_stock,
            quantity=quantity,
            unit_price=product_stock.effective_price,
            total_price=product_stock.effective_price * quantity
        )

        sale.recalculate_total()
        created_count += 1

    return created_count
