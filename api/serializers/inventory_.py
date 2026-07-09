from rest_framework import serializers
from stores.models import (
    InventoryMovement, InventoryMovementItem,
    InventoryAudit, InventoryAuditItem,
    ProductStock,
)


# ═══════════════════════════════════════════════════════════════════
# Inventory Movement
# ═══════════════════════════════════════════════════════════════════

class InventoryMovementItemListSerializer(serializers.ModelSerializer):
    """Élément d'un mouvement d'inventaire (lecture)."""
    product_name = serializers.CharField(
        source='product_stock.product.name', read_only=True)

    class Meta:
        model = InventoryMovementItem
        fields = ['id', 'product_name', 'quantity', 'comment']
        read_only_fields = fields


class InventoryMovementListSerializer(serializers.ModelSerializer):
    """Mouvement d'inventaire (liste / détail)."""
    items = InventoryMovementItemListSerializer(many=True, read_only=True)
    created_by_name = serializers.SerializerMethodField()
    store_name = serializers.CharField(
        source='store.name', read_only=True, allow_null=True)

    class Meta:
        model = InventoryMovement
        fields = [
            'id', 'movement_type', 'reason', 'comment',
            'reference', 'store_name',
            'created_by_name', 'created_at',
            'items',
        ]
        read_only_fields = fields

    def get_created_by_name(self, obj):
        user = obj.created_by
        if user is None:
            return None
        first = (user.first_name or '').strip()
        last = (user.last_name or '').strip()
        return f'{first} {last}'.strip() or None


class InventoryMovementItemCreateSerializer(serializers.Serializer):
    """Élément d'un mouvement d'inventaire (création)."""
    product_stock_id = serializers.UUIDField()
    quantity = serializers.IntegerField(min_value=1)
    comment = serializers.CharField(required=False, allow_blank=True, default='')


class InventoryMovementCreateSerializer(serializers.Serializer):
    """Création d'un mouvement d'inventaire avec ses items."""
    movement_type = serializers.ChoiceField(choices=['entry', 'exit'])
    reason = serializers.CharField(max_length=512)
    comment = serializers.CharField(required=False, allow_blank=True, default='')
    reference = serializers.CharField(required=False, allow_blank=True, default='')
    items = InventoryMovementItemCreateSerializer(many=True, min_length=1)


# ═══════════════════════════════════════════════════════════════════
# Inventory Audit
# ═══════════════════════════════════════════════════════════════════

class InventoryAuditItemListSerializer(serializers.ModelSerializer):
    """Élément d'un audit d'inventaire (lecture)."""
    product_name = serializers.CharField(
        source='product_stock.product.name', read_only=True)

    class Meta:
        model = InventoryAuditItem
        fields = [
            'id', 'product_name',
            'quantity_expected', 'quantity_found', 'discrepancy',
            'comment',
        ]
        read_only_fields = fields


class InventoryAuditListSerializer(serializers.ModelSerializer):
    """Audit d'inventaire (liste / détail)."""
    items = InventoryAuditItemListSerializer(many=True, read_only=True)
    created_by_name = serializers.SerializerMethodField()
    validated_by_name = serializers.SerializerMethodField()
    store_name = serializers.CharField(
        source='store.name', read_only=True, allow_null=True)

    class Meta:
        model = InventoryAudit
        fields = [
            'id', 'status', 'reason', 'comment',
            'store_name',
            'created_by_name',
            'validated_by_name',
            'stock_snapshot_at', 'created_at',
            'items',
        ]
        read_only_fields = fields

    def get_created_by_name(self, obj):
        user = obj.created_by
        if user is None:
            return None
        first = (user.first_name or '').strip()
        last = (user.last_name or '').strip()
        return f'{first} {last}'.strip() or None

    def get_validated_by_name(self, obj):
        user = obj.validated_by
        if user is None:
            return None
        first = (user.first_name or '').strip()
        last = (user.last_name or '').strip()
        return f'{first} {last}'.strip() or None


class InventoryAuditItemCreateSerializer(serializers.Serializer):
    """Élément d'un audit d'inventaire (création)."""
    product_stock_id = serializers.UUIDField()
    quantity_found = serializers.IntegerField(min_value=0)
    comment = serializers.CharField(required=False, allow_blank=True, default='')
    quantity = serializers.IntegerField(read_only=True)


class InventoryAuditCreateSerializer(serializers.Serializer):
    """Création d'un audit d'inventaire avec ses items."""
    reason = serializers.CharField(max_length=512)
    comment = serializers.CharField(required=False, allow_blank=True, default='')
    items = InventoryAuditItemCreateSerializer(many=True, min_length=1)
