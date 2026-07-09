from django.db import transaction, IntegrityError
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework.pagination import PageNumberPagination
from rest_framework.permissions import IsAuthenticated
from rest_framework.exceptions import ValidationError

from api.permissions import IsVendorOrCashierOrSupervisor, _get_current_organization, _get_current_role
from api.serializers.inventory_ import (
    InventoryMovementListSerializer, InventoryMovementCreateSerializer,
    InventoryAuditListSerializer, InventoryAuditCreateSerializer,
)
from cafette.context import set_current_organization
from stores.models import (
    InventoryMovement, InventoryMovementItem,
    InventoryAudit, InventoryAuditItem,
    ProductStock,
)


class _InventoryPagination(PageNumberPagination):
    page_size = 20
    page_size_query_param = 'page_size'
    max_page_size = 100


def _flatten_validation_errors(errors: dict[str, list[str]]) -> list[str]:
    messages: list[str] = []
    for key, value in errors.items():
        if isinstance(value, list) and value:
            for item in value:
                if isinstance(item, str):
                    messages.append(f'{key}: {item}')
                elif isinstance(item, dict):
                    messages.extend(_flatten_validation_errors(item))
        elif isinstance(value, dict):
            messages.extend(_flatten_validation_errors(value))
    return messages


# ═══════════════════════════════════════════════════════════════════
# Inventory Movements
# ═══════════════════════════════════════════════════════════════════

class InventoryMovementListView(APIView):
    """Liste des mouvements d'inventaire (GET) + création (POST)."""
    permission_classes = [IsVendorOrCashierOrSupervisor]

    def get(self, request):
        org = _get_current_organization(request)
        if not org:
            return Response(
                {'detail': 'Aucune organisation assignée.'},
                status=status.HTTP_403_FORBIDDEN,
            )
        set_current_organization(org)
        qs = InventoryMovement.objects.filter(
            organization=org,
        ).select_related(
            'store', 'created_by',
        ).prefetch_related(
            'items__product_stock__product',
        ).order_by('-created_at')

        movement_type = request.query_params.get('type')
        if movement_type in ('entry', 'exit'):
            qs = qs.filter(movement_type=movement_type)

        paginator = _InventoryPagination()
        page = paginator.paginate_queryset(qs, request)
        serializer = InventoryMovementListSerializer(page, many=True)
        return paginator.get_paginated_response(serializer.data)

    def post(self, request):
        org = _get_current_organization(request)
        if not org:
            return Response(
                {'detail': 'Aucune organisation assignée.'},
                status=status.HTTP_403_FORBIDDEN,
            )
        set_current_organization(org)

        role = _get_current_role(request)
        if role not in ('supervisor', 'admin', 'super_admin'):
            return Response(
                {'detail': 'Seul un superviseur ou admin peut créer un mouvement.'},
                status=status.HTTP_403_FORBIDDEN,
            )

        serializer = InventoryMovementCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        product_ids = [item['product_stock_id'] for item in data['items']]
        if len(product_ids) != len(set(product_ids)):
            raise ValidationError({
                'items': 'Chaque produit ne peut apparaître qu’une seule fois.'
            })

        with transaction.atomic():
            try:
                movement = InventoryMovement.objects.create(
                    organization=org,
                    movement_type=data['movement_type'],
                    reason=data['reason'],
                    comment=data.get('comment', ''),
                    reference=data.get('reference', ''),
                    created_by=request.user,
                )
                for item_data in data['items']:
                    ps = ProductStock.objects.filter(
                        pk=item_data['product_stock_id'],
                        organization=org,
                    ).first()
                    if not ps:
                        raise ValidationError({
                            'items': f"ProductStock {item_data['product_stock_id']} introuvable."
                        })
                    InventoryMovementItem.objects.create(
                        inventory_movement=movement,
                        product_stock=ps,
                        quantity=item_data['quantity'],
                        comment=item_data.get('comment', ''),
                    )
            except ValidationError:
                raise
            except ValueError as exc:
                raise ValidationError({'items': str(exc)}) from exc
            except IntegrityError as exc:
                raise ValidationError({
                    'items': 'Doublon de produit détecté ou contrainte invalide.'
                }) from exc

        result = InventoryMovement.objects.filter(pk=movement.pk).select_related(
            'store', 'created_by',
        ).prefetch_related('items__product_stock__product').first()
        return Response(
            InventoryMovementListSerializer(result).data,
            status=status.HTTP_201_CREATED,
        )



# ═══════════════════════════════════════════════════════════════════
# Inventory Audits
# ═══════════════════════════════════════════════════════════════════

class InventoryAuditListView(APIView):
    """Liste des audits d'inventaire (GET) + création (POST)."""
    permission_classes = [IsVendorOrCashierOrSupervisor]

    def get(self, request):
        org = _get_current_organization(request)
        if not org:
            return Response(
                {'detail': 'Aucune organisation assignée.'},
                status=status.HTTP_403_FORBIDDEN,
            )
        set_current_organization(org)
        qs = InventoryAudit.objects.filter(
            organization=org,
        ).select_related(
            'store', 'created_by', 'validated_by',
        ).prefetch_related(
            'items__product_stock__product',
        ).order_by('-created_at')

        status_filter = request.query_params.get('status')
        valid_statuses = ('pending', 'in_progress', 'validated', 'unvalidated')
        if status_filter in valid_statuses:
            qs = qs.filter(status=status_filter)

        paginator = _InventoryPagination()
        page = paginator.paginate_queryset(qs, request)
        serializer = InventoryAuditListSerializer(page, many=True)
        return paginator.get_paginated_response(serializer.data)

    def post(self, request):
        org = _get_current_organization(request)
        if not org:
            return Response(
                {'detail': 'Aucune organisation assignée.'},
                status=status.HTTP_403_FORBIDDEN,
            )
        set_current_organization(org)

        role = _get_current_role(request)
        if role not in ('supervisor', 'admin', 'super_admin'):
            return Response(
                {'detail': 'Seul un superviseur ou admin peut créer un audit.'},
                status=status.HTTP_403_FORBIDDEN,
            )

        serializer = InventoryAuditCreateSerializer(data=request.data)
        if not serializer.is_valid():
            errors = serializer.errors
            messages = _flatten_validation_errors(errors)
            return Response(
                {
                    'message': ' '.join(messages) if messages else 'Données incorrectes.',
                    'errors': errors,
                },
                status=status.HTTP_400_BAD_REQUEST,
            )
        data = serializer.validated_data

        with transaction.atomic():
            audit = InventoryAudit.objects.create(
                organization=org,
                reason=data['reason'],
                comment=data.get('comment', ''),
                status='in_progress',
                created_by=request.user,
            )
            for item_data in data['items']:
                ps = ProductStock.objects.filter(
                    pk=item_data['product_stock_id'],
                    organization=org,
                ).first()
                if not ps:
                    raise ValueError(
                        f"ProductStock {item_data['product_stock_id']} introuvable."
                    )
                InventoryAuditItem.objects.create(
                    inventory_audit=audit,
                    product_stock=ps,
                    quantity_found=item_data['quantity_found'],
                    comment=item_data.get('comment', ''),
                )

        result = InventoryAudit.objects.filter(pk=audit.pk).select_related(
            'store', 'created_by', 'validated_by',
        ).prefetch_related('items__product_stock__product').first()
        return Response(
            InventoryAuditListSerializer(result).data,
            status=status.HTTP_201_CREATED,
        )


class InventoryAuditValidateView(APIView):
    """Valider un audit d'inventaire (POST)."""
    permission_classes = [IsVendorOrCashierOrSupervisor]

    def post(self, request, pk):
        org = _get_current_organization(request)
        if not org:
            return Response(
                {'detail': 'Aucune organisation assignée.'},
                status=status.HTTP_403_FORBIDDEN,
            )
        set_current_organization(org)

        role = _get_current_role(request)
        if role not in ('supervisor', 'admin', 'super_admin'):
            return Response(
                {'detail': 'Seul un superviseur ou admin peut valider un audit.'},
                status=status.HTTP_403_FORBIDDEN,
            )

        audit = InventoryAudit.objects.filter(
            pk=pk, organization=org,
        ).first()
        if not audit:
            return Response(
                {'detail': 'Audit introuvable.'},
                status=status.HTTP_404_NOT_FOUND,
            )

        apply_adjustments = request.data.get('apply_adjustments', False)
        if apply_adjustments:
            try:
                audit.apply_adjustments()
            except Exception as e:
                return Response(
                    {'detail': str(e)},
                    status=status.HTTP_400_BAD_REQUEST,
                )

        try:
            audit.validate_audit(request.user)
        except Exception as e:
            return Response(
                {'detail': str(e)},
                status=status.HTTP_400_BAD_REQUEST,
            )

        result = InventoryAudit.objects.filter(pk=audit.pk).select_related(
            'store', 'created_by', 'validated_by',
        ).prefetch_related('items__product_stock__product').first()
        return Response(InventoryAuditListSerializer(result).data)
