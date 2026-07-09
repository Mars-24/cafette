from django.utils import timezone
from rest_framework import serializers
from stores.models import (
    Store, Product, ProductCategory, ProductSubcategory,
    ProductStock, Sale, SaleItem,
    Reservation, ReservationItem,
)


class ProductStockPOSSerializer(serializers.ModelSerializer):
    """Product + stock for POS list."""
    product_name = serializers.CharField(source='product.name', read_only=True)
    product_code = serializers.CharField(source='product.code_name', read_only=True)
    product_id = serializers.CharField(source='product.id', read_only=True)
    subcategory_id = serializers.SerializerMethodField()
    effective_price = serializers.SerializerMethodField()
    effective_cost = serializers.SerializerMethodField()
    category_name = serializers.SerializerMethodField()
    subcategory_name = serializers.SerializerMethodField()
    category_full = serializers.SerializerMethodField()
    image_url = serializers.SerializerMethodField()
    min_stock_threshold = serializers.IntegerField(
        source='product.min_stock_threshold', read_only=True)
    max_stock_threshold = serializers.IntegerField(
        source='product.max_stock_threshold', read_only=True)
    is_reservable = serializers.BooleanField(
        source='product.is_reservable', read_only=True)

    class Meta:
        model = ProductStock
        fields = [
            'id', 'product_id', 'subcategory_id', 'product_name', 'product_code', 'quantity',
            'effective_price', 'effective_cost',
            'category_name', 'subcategory_name', 'category_full',
            'image_url', 'min_stock_threshold', 'max_stock_threshold',
            'is_reservable',
        ]
        read_only_fields = fields

    def get_effective_price(self, obj):
        return float(obj.effective_price)

    def get_effective_cost(self, obj):
        cost = obj.effective_cost
        return float(cost) if cost else None

    def get_subcategory_id(self, obj):
        if obj.product and obj.product.subcategory:
            return str(obj.product.subcategory.id)
        return None

    def get_category_name(self, obj):
        if obj.product and obj.product.subcategory:
            return obj.product.subcategory.category.name
        return None

    def get_subcategory_name(self, obj):
        if obj.product and obj.product.subcategory:
            return obj.product.subcategory.name
        return None

    def get_category_full(self, obj):
        try:
            return obj.product_categorization
        except Exception:
            return None

    def get_image_url(self, obj):
        if not obj.product or not obj.product.image:
            return None
        request = self.context.get('request')
        if request:
            return request.build_absolute_uri(obj.product.image.url)
        return obj.product.image.url


class ReservationCreateItemSerializer(serializers.Serializer):
    """Payload d'un item de réservation (création)."""
    product_stock_id = serializers.UUIDField()
    quantity = serializers.IntegerField(min_value=1)


class ReservationCreateSerializer(serializers.Serializer):
    """Payload de création d'une réservation.

    Note: la réponse API renverra une représentation en lecture via
    ReservationListSerializer.
    """
    store_id = serializers.UUIDField()
    card_account_id = serializers.UUIDField()
    reserved_for = serializers.DateTimeField()
    notes = serializers.CharField(required=False, allow_blank=True, default='')
    items = ReservationCreateItemSerializer(many=True)


class SaleItemListSerializer(serializers.ModelSerializer):
    product_name = serializers.CharField(
        source='product_stock.product.name',
        read_only=True,
    )
    product_stock_id = serializers.UUIDField(
        source='product_stock.id',
        read_only=True,
    )

    class Meta:
        model = SaleItem
        fields = [
            'id',
            'product_name',
            'product_stock_id',
            'quantity',
            'unit_price',
            'total_price',
        ]


class SaleListSerializer(serializers.ModelSerializer):
    items = SaleItemListSerializer(many=True, read_only=True)
    card_account_number = serializers.CharField(
        source='card_account.card_number', read_only=True, allow_null=True
    )
    vendor_first_name = serializers.CharField(
        source='vendor.first_name', read_only=True, allow_null=True
    )
    vendor_last_name = serializers.CharField(
        source='vendor.last_name', read_only=True, allow_null=True
    )
    cardholder_name = serializers.SerializerMethodField()
    is_canceled = serializers.SerializerMethodField()
    canceled_by = serializers.SerializerMethodField()
    canceled_at = serializers.SerializerMethodField()
    is_from_reservation = serializers.SerializerMethodField()
    store_name = serializers.SerializerMethodField()
    reservation_reserved_for = serializers.SerializerMethodField()

    class Meta:
        model = Sale
        fields = [
            'id',
            'status',
            'total_amount',
            'created_at',
            'card_account',
            'card_account_number',
            'items',
            'vendor_first_name',
            'vendor_last_name',
            'cardholder_name',
            'is_canceled',
            'is_from_reservation',
            'store_name',
            'reservation_reserved_for',
            'notes',
            'canceled_by',
            'canceled_at',
            'canceled_by_name',
        ]
        read_only_fields = fields

    def get_cardholder_name(self, obj):
        card = getattr(obj, 'card_account', None)
        if not card:
            return None
        first = (getattr(card, 'holder_first_name', '') or '').strip()
        last = (getattr(card, 'holder_last_name', '') or '').strip()
        full_name = f'{first} {last}'.strip()
        return full_name if full_name else None

    def get_is_canceled(self, obj):
        """Vérifie si la vente est annulée via la propriété du modèle."""
        return obj.is_canceled

    def _parse_cancellation_info(self, obj):
        notes = getattr(obj, 'notes', None) or ''
        if not notes:
            return {'canceled_by': None, 'canceled_at': None}
        import re

        match = re.search(
            r'\[ANNUL[ÉE]+\s+le\s+([\d\-]+\s+[\d:]+)\s+par\s+([^\]]+)\]'
            ,
            notes,
            flags=re.IGNORECASE,
        )
        if not match:
            return {'canceled_by': None, 'canceled_at': None}
        return {
            'canceled_at': (match.group(1) or '').strip() or None,
            'canceled_by': (match.group(2) or '').strip() or None,
        }

    def get_canceled_by(self, obj):
        name = (getattr(obj, 'canceled_by_name', None) or '').strip()
        if name:
            return name
        return self._parse_cancellation_info(obj).get('canceled_by')

    def get_canceled_at(self, obj):
        canceled_at = getattr(obj, 'canceled_at', None)
        if canceled_at:
            return timezone.localtime(canceled_at).strftime('%Y-%m-%d %H:%M')
        return self._parse_cancellation_info(obj).get('canceled_at')

    def get_card_account_number(self, obj):
        if obj.card_account:
            return obj.card_account.card_number
        else:
            return None

    def get_is_from_reservation(self, obj):
        return obj.is_via_reservation

    def get_store_name(self, obj):
        store = getattr(obj, 'store', None)
        return store.name if store else None

    def get_reservation_reserved_for(self, obj):
        reservation = getattr(obj, 'reservation', None)
        if reservation and reservation.reserved_for:
            return reservation.reserved_for.isoformat()
        return None


class ReservationItemListSerializer(serializers.ModelSerializer):
    """Ligne de réservation (lecture).

    Expose des champs dérivés utiles côté UI (ex: nom produit) sans nécessiter
    d'appels supplémentaires.
    """
    product_name = serializers.CharField(
        source='product_stock.product.name',
        read_only=True,
    )
    product_stock_id = serializers.UUIDField(
        source='product_stock.id',
        read_only=True,
    )

    class Meta:
        model = ReservationItem
        fields = [
            'id',
            'product_name',
            'product_stock_id',
            'quantity',
            'unit_price',
            'total_price',
        ]
        read_only_fields = fields


class ReservationListSerializer(serializers.ModelSerializer):
    """Réservation (lecture) avec ses items imbriqués."""
    items = ReservationItemListSerializer(many=True, read_only=True)
    sale = SaleListSerializer(read_only=True)
    card_account_number = serializers.CharField(
        source='card_account.card_number', read_only=True, allow_null=True
    )
    store_name = serializers.CharField(source='store.name', read_only=True)
    sale_id = serializers.UUIDField(source='sale.id', read_only=True, allow_null=True)

    class Meta:
        model = Reservation
        fields = [
            'id',
            'status',
            'store',
            'store_name',
            'card_account',
            'card_account_number',
            'reserved_for',
            'notes',
            'total_amount',
            'sale',
            'sale_id',
            'items',
            'created_at',
            'updated_at',
        ]
        read_only_fields = fields


# ═══════════════════════════════════════════════════════════════════
# Store CRUD
# ═══════════════════════════════════════════════════════════════════

class StoreListSerializer(serializers.ModelSerializer):
    """Magasin (lecture)."""
    class Meta:
        model = Store
        fields = ['id', 'name', 'address', 'created_at', 'updated_at']
        read_only_fields = fields


class StoreCreateUpdateSerializer(serializers.Serializer):
    """Création / modification d'un magasin."""
    name = serializers.CharField(max_length=120)
    address = serializers.CharField(max_length=255, required=False, allow_blank=True, default='')


# ═══════════════════════════════════════════════════════════════════
# Product CRUD
# ═══════════════════════════════════════════════════════════════════

class ProductListSerializer(serializers.ModelSerializer):
    """Produit (lecture)."""
    category_name = serializers.CharField(
        source='subcategory.category.name', read_only=True)
    subcategory_name = serializers.CharField(
        source='subcategory.name', read_only=True)
    subcategory_id = serializers.CharField(
        source='subcategory.id', read_only=True)
    image_url = serializers.SerializerMethodField()

    class Meta:
        model = Product
        fields = [
            'id', 'name', 'code_name', 'description', 'brand',
            'price', 'cost', 'is_active', 'is_reservable',
            'min_stock_threshold', 'max_stock_threshold',
            'category_name', 'subcategory_id', 'subcategory_name', 'image_url',
            'created_at', 'updated_at',
        ]
        read_only_fields = fields

    def get_image_url(self, obj):
        if not obj.image:
            return None
        request = self.context.get('request')
        if request:
            return request.build_absolute_uri(obj.image.url)
        return obj.image.url


class ProductCreateUpdateSerializer(serializers.Serializer):
    """Création / modification d'un produit."""
    name = serializers.CharField(max_length=150)
    subcategory_id = serializers.UUIDField()
    brand = serializers.CharField(max_length=50, required=False, allow_blank=True, default='')
    description = serializers.CharField(required=False, allow_blank=True, default='')
    price = serializers.DecimalField(max_digits=12, decimal_places=2)
    cost = serializers.DecimalField(max_digits=12, decimal_places=2, required=False, allow_null=True, default=None)
    is_active = serializers.BooleanField(required=False, default=True)
    is_reservable = serializers.BooleanField(required=False, default=False)
    min_stock_threshold = serializers.IntegerField(required=False, default=5)
    max_stock_threshold = serializers.IntegerField(required=False, default=13)


# ═══════════════════════════════════════════════════════════════════
# ProductStock gestion
# ═══════════════════════════════════════════════════════════════════

class ProductStockUpdateSerializer(serializers.Serializer):
    """Modification du prix ou ajustement du stock."""
    price = serializers.DecimalField(
        max_digits=12, decimal_places=2, required=False, allow_null=True)
    quantity_adjustment = serializers.IntegerField(
        required=False, default=0,
        help_text="Ajustement relatif (+/- unités). 0 = pas de changement.")
    reason = serializers.CharField(
        max_length=512, required=False, allow_blank=True, default='')


# ═══════════════════════════════════════════════════════════════════
# Catégories
# ═══════════════════════════════════════════════════════════════════

class ProductCategorySerializer(serializers.ModelSerializer):
    """Catégorie de produit."""
    subcategories_count = serializers.SerializerMethodField()

    class Meta:
        model = ProductCategory
        fields = ['id', 'name', 'description', 'subcategories_count']
        read_only_fields = ['id', 'subcategories_count']

    def get_subcategories_count(self, obj):
        return obj.product_subcategories.count()


class ProductSubcategorySerializer(serializers.ModelSerializer):
    """Sous-catégorie de produit."""
    category_name = serializers.CharField(
        source='category.name', read_only=True)

    class Meta:
        model = ProductSubcategory
        fields = ['id', 'name', 'category', 'category_name']
        read_only_fields = ['id', 'category_name']
