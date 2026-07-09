from rest_framework import serializers
from cards.models import CardAccount, CardRecharge, CardPurchase, CardPurchaseItem



class BaseMobilePaymentSerializer(serializers.Serializer):
    """Validation commune pour les recharges mobiles SEMOA."""

    amount = serializers.IntegerField(min_value=1)
    network = serializers.CharField()
    phone = serializers.CharField()

    allowed_networks = ('FLOOZ', 'TMONEY')

    def validate_network(self, value: str) -> str:
        network = (value or '').strip().upper()
        if network not in self.allowed_networks:
            raise serializers.ValidationError('Réseau mobile invalide (FLOOZ ou TMONEY requis).')
        return network

    def validate_phone(self, value: str) -> str:
        digits = ''.join(ch for ch in str(value) if ch.isdigit())
        if len(digits) < 8:
            raise serializers.ValidationError('Numéro de téléphone invalide (8 chiffres minimum).')
        return str(value).strip()


class CardholderMobilePaymentSerializer(BaseMobilePaymentSerializer):
    """Données envoyées par un parent/détenteur pour initier une recharge mobile."""

    card_id = serializers.UUIDField(required=False)


class StaffMobilePaymentSerializer(BaseMobilePaymentSerializer):
    """Données envoyées par un staff pour initier une recharge mobile."""

    card_account_id = serializers.UUIDField()


class CardAccountSerializer(serializers.ModelSerializer):
    """Card detail for /me/card/. Exposes linked_parent_name and card_file_url for students."""
    linked_parent_name = serializers.SerializerMethodField()
    card_file_url = serializers.SerializerMethodField()
    consultation_token = serializers.SerializerMethodField()

    class Meta:
        model = CardAccount
        fields = [
            'id', 'card_number', 'status', 'holder_type',
            'holder_first_name', 'holder_last_name', 'holder_phone_number',
            'balance', 'qr_hash', 'organization',
            'linked_parent_name', 'card_file_url', 'consultation_token',
        ]
        read_only_fields = fields

    def get_linked_parent_name(self, card_account):
        first_parent = card_account.parents.select_related('user').first()
        if first_parent and first_parent.user:
            return first_parent.user.full_name()
        return None

    def get_card_file_url(self, card_account):
        if not card_account.card_file:
            return None
        request = self.context.get('request')
        if request:
            return request.build_absolute_uri(card_account.card_file.url)
        return card_account.card_file.url

    def get_consultation_token(self, card_account):
        from api.services.consultation_token import build_consultation_token

        return build_consultation_token(card_id=str(card_account.id))


class CardRechargeListSerializer(serializers.ModelSerializer):
    """Light recharge for list."""
    holder_name = serializers.SerializerMethodField()
    card_account_number = serializers.SerializerMethodField()
    created_by_name = serializers.SerializerMethodField()
    card_balance = serializers.SerializerMethodField()
    canceled_by = serializers.SerializerMethodField()
    canceled_at = serializers.SerializerMethodField()

    class Meta:
        model = CardRecharge
        fields = [
            'id',
            'amount',
            'original_amount',
            'payment_method',
            'status',
            'created_at',
            'holder_name',
            'card_account_number',
            'created_by_name',
            'card_balance',
            'notes',
            'canceled_by',
            'canceled_at',
        ]
        read_only_fields = fields

    def get_holder_name(self, obj):
        ca = obj.card_account
        if ca:
            first = ca.holder_first_name or ''
            last = ca.holder_last_name or ''
            name = f'{first} {last}'.strip()
            return name if name else None
        return None
    
    def get_card_account_number(self, obj):
        if obj.card_account:
            return obj.card_account.card_number
        else:
            return None

    def get_card_balance(self, obj):
        if obj.card_account:
            return obj.card_account.balance
        return None

    def get_created_by_name(self, obj):
        user = obj.created_by
        if user is None:
            return None
        first = (user.first_name or '').strip()
        last = (user.last_name or '').strip()
        full_name = f'{first} {last}'.strip()
        if full_name:
            return full_name
        username = (user.username or '').strip()
        return username or None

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
        return self._parse_cancellation_info(obj).get('canceled_by')

    def get_canceled_at(self, obj):
        return self._parse_cancellation_info(obj).get('canceled_at')


class CardRechargeCreateSerializer(serializers.ModelSerializer):
    """Create a recharge (optional)."""
    class Meta:
        model = CardRecharge
        fields = ['amount', 'payment_method']

    def create(self, validated_data):
        card_account = self.context['card_account']
        user = self.context['request'].user
        validated_data['card_account'] = card_account
        validated_data['created_by'] = user
        validated_data['status'] = 'pending'
        return super().create(validated_data)


class CardPurchaseItemSerializer(serializers.ModelSerializer):
    product_name = serializers.CharField(source='product_stock.product.name', read_only=True)
    quantity = serializers.IntegerField()
    unit_price = serializers.DecimalField(max_digits=12, decimal_places=2, read_only=True)
    total_price = serializers.DecimalField(max_digits=12, decimal_places=2, read_only=True)

    class Meta:
        model = CardPurchaseItem
        fields = ['id', 'product_name', 'quantity', 'unit_price', 'total_price']


class CardPurchaseListSerializer(serializers.ModelSerializer):
    items = CardPurchaseItemSerializer(many=True, read_only=True)
    store_name = serializers.SerializerMethodField()
    vendor_name = serializers.SerializerMethodField()
    status = serializers.SerializerMethodField()
    holder_name = serializers.SerializerMethodField()
    card_account_number = serializers.SerializerMethodField()
    is_canceled = serializers.SerializerMethodField()

    class Meta:
        model = CardPurchase
        fields = [
            'id', 'total_amount', 'created_at', 'items',
            'store_name', 'vendor_name', 'status',
            'holder_name', 'card_account_number', 'is_canceled',
        ]
        read_only_fields = fields

    def get_store_name(self, obj):
        return obj.sale.store.name if obj.sale and obj.sale.store else None

    def get_vendor_name(self, obj):
        if obj.sale and obj.sale.vendor:
            full = f"{obj.sale.vendor.first_name} {obj.sale.vendor.last_name}".strip()
            return full if full else obj.sale.vendor.username
        return None

    def get_status(self, obj):
        return obj.sale.status if obj.sale else None

    def get_holder_name(self, obj):
        if not obj.sale:
            return None
        return obj.child_name or None

    def get_card_account_number(self, obj):
        card_account = obj.sale.card_account if obj.sale else None
        if not card_account:
            return None
        return card_account.card_number

    def get_is_canceled(self, obj):
        return obj.sale.is_canceled if obj.sale else False
