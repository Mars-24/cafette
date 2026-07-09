from rest_framework import serializers

from stores.models import CashClosing, CashClosingItem


class CashClosingItemListSerializer(serializers.ModelSerializer):
    """Détail d'une ligne de fermeture de caisse."""

    denomination_label = serializers.CharField(
        source='get_denomination_display', read_only=True)

    class Meta:
        model = CashClosingItem
        fields = ['denomination', 'denomination_label', 'count', 'total_amount']
        read_only_fields = fields


class CashClosingSerializer(serializers.ModelSerializer):
    """Sérialiseur lecture de la fermeture de caisse."""

    initiator_name = serializers.SerializerMethodField()
    validator_name = serializers.SerializerMethodField()
    items = CashClosingItemListSerializer(many=True, read_only=True)

    class Meta:
        model = CashClosing
        fields = [
            'id',
            'closing_date',
            'balance_expected',
            'balance_counted',
            'difference',
            'comment',
            'created_at',
            'initiator_name',
            'validator_name',
            'items',
        ]
        read_only_fields = fields

    def get_initiator_name(self, obj):
        user = obj.initiator
        if user is None:
            return None
        first = (user.first_name or '').strip()
        last = (user.last_name or '').strip()
        return f'{first} {last}'.strip() or None

    def get_validator_name(self, obj):
        user = obj.validator
        if user is None:
            return None
        first = (user.first_name or '').strip()
        last = (user.last_name or '').strip()
        return f'{first} {last}'.strip() or None


class CashClosingItemCreateSerializer(serializers.Serializer):
    """Ligne utilisée lors de la création d'une fermeture de caisse."""

    denomination = serializers.ChoiceField(
        choices=CashClosingItem.FCFA_DENOMINATIONS)
    count = serializers.IntegerField(min_value=0)


class CashClosingCreateSerializer(serializers.Serializer):
    """Données nécessaires pour créer une fermeture de caisse."""

    closing_date = serializers.DateField()
    balance_expected = serializers.IntegerField(
        required=False,
        min_value=0,
        default=0,
        help_text="Solde théorique attendu pour la journée.",
    )
    comment = serializers.CharField(required=False, allow_blank=True, default='')
    items = CashClosingItemCreateSerializer(many=True, min_length=1)

    def validate_items(self, value):
        if not any(item.get('count', 0) > 0 for item in value):
            raise serializers.ValidationError(
                'Au moins une coupure doit avoir un nombre strictement positif.'
            )
        return value
