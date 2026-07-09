"""
Vues API pour la gestion des magasins, produits, stock et catégories.
Accessible aux superviseurs et admins.
"""
import logging
from datetime import timedelta
from decimal import Decimal
from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from django.shortcuts import get_object_or_404
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status
from rest_framework.pagination import PageNumberPagination

from api.permissions import IsVendorOrCashierOrSupervisor, _get_current_organization, _get_current_role
from api.serializers.store_ import (
    StoreListSerializer, StoreCreateUpdateSerializer,
    ProductListSerializer, ProductCreateUpdateSerializer,
    ProductStockUpdateSerializer, ProductStockPOSSerializer,
    ProductCategorySerializer, ProductSubcategorySerializer,
    ReservationListSerializer, ReservationCreateSerializer,
)
from cafette.context import set_current_organization
from cards.models import CardAccount
from cards.utils import finalize_sale
from api.views.pos_views import DailyLimitExceeded, validate_card_daily_limit
from stores.models import (
    Store, Product, ProductCategory, ProductSubcategory, ProductStock,
    Sale, SaleItem,
    Reservation, ReservationItem,
)

logger = logging.getLogger(__name__)

MIN_AUTHORIZED_BALANCE = Decimal('-3000')


def _require_supervisor(request):
    """Vérifie que l'utilisateur est supervisor ou admin. Retourne (org, error_response)."""
    org = _get_current_organization(request)
    if not org:
        return None, Response(
            {'detail': 'Aucune organisation assignée.'},
            status=status.HTTP_403_FORBIDDEN,
        )
    set_current_organization(org)
    role = _get_current_role(request)
    if role not in ('supervisor', 'admin', 'super_admin', 'vendor', 'cashier'):
        return None, Response(
            {'detail': 'Accès réservé aux superviseurs et admins.'},
            status=status.HTTP_403_FORBIDDEN,
        )
    return org, None


def _require_management_user(request):
    """Vérifie que l'utilisateur appartient à une organisation et a un rôle autorisé.

    Inclut vendor/cashier pour permettre l'usage depuis l'app Flutter.
    """
    org = _get_current_organization(request)
    if not org:
        return None, Response(
            {'detail': 'Aucune organisation assignée.'},
            status=status.HTTP_403_FORBIDDEN,
        )
    set_current_organization(org)
    role = _get_current_role(request)
    if role not in ('vendor', 'cashier', 'supervisor', 'admin', 'super_admin'):
        return None, Response(
            {'detail': 'Accès non autorisé.'},
            status=status.HTTP_403_FORBIDDEN,
        )
    return org, None


class _Pagination(PageNumberPagination):
    page_size = 20
    page_size_query_param = 'page_size'
    max_page_size = 100


# ═══════════════════════════════════════════════════════════════════
# Store CRUD
# ═══════════════════════════════════════════════════════════════════

class StoreListCreateView(APIView):
    """Liste des magasins (GET) + création (POST)."""
    permission_classes = [IsVendorOrCashierOrSupervisor]

    def get(self, request):
        org, err = _require_supervisor(request)
        if err:
            return err
        qs = Store.objects.filter(organization=org).order_by('name')
        serializer = StoreListSerializer(qs, many=True)
        return Response(serializer.data)

    def post(self, request):
        org, err = _require_supervisor(request)
        if err:
            return err
        serializer = StoreCreateUpdateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        store = Store.objects.create(
            organization=org,
            name=data['name'],
            address=data.get('address', ''),
        )
        return Response(
            StoreListSerializer(store).data,
            status=status.HTTP_201_CREATED,
        )


class StoreDetailView(APIView):
    """Détail / modification / suppression d'un magasin (GET/PUT/DELETE)."""
    permission_classes = [IsVendorOrCashierOrSupervisor]

    def get(self, request, pk):
        org, err = _require_supervisor(request)
        if err:
            return err
        store = Store.objects.filter(pk=pk, organization=org).first()
        if not store:
            return Response(
                {'detail': 'Magasin introuvable.'},
                status=status.HTTP_404_NOT_FOUND,
            )
        return Response(StoreListSerializer(store).data)

    def put(self, request, pk):
        org, err = _require_supervisor(request)
        if err:
            return err
        store = Store.objects.filter(pk=pk, organization=org).first()
        if not store:
            return Response(
                {'detail': 'Magasin introuvable.'},
                status=status.HTTP_404_NOT_FOUND,
            )
        serializer = StoreCreateUpdateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        store.name = data['name']
        store.address = data.get('address', '')
        store.save(update_fields=['name', 'address', 'updated_at'])
        return Response(StoreListSerializer(store).data)

    def delete(self, request, pk):
        org, err = _require_supervisor(request)
        if err:
            return err
        store = Store.objects.filter(pk=pk, organization=org).first()
        if not store:
            return Response(
                {'detail': 'Magasin introuvable.'},
                status=status.HTTP_404_NOT_FOUND,
            )
        store.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


# ═══════════════════════════════════════════════════════════════════
# Product CRUD
# ═══════════════════════════════════════════════════════════════════

class ProductListCreateView(APIView):
    """Liste des produits (GET) + création (POST)."""
    permission_classes = [IsVendorOrCashierOrSupervisor]

    def get(self, request):
        org, err = _require_supervisor(request)
        if err:
            return err
        qs = Product.objects.filter(
            organization=org,
        ).select_related(
            'subcategory__category',
        ).order_by('name')
        is_active = request.query_params.get('is_active')
        if is_active is not None:
            qs = qs.filter(is_active=is_active.lower() == 'true')
        paginator = _Pagination()
        page = paginator.paginate_queryset(qs, request)
        serializer = ProductListSerializer(page, many=True, context={'request': request})
        return paginator.get_paginated_response(serializer.data)

    def post(self, request):
        org, err = _require_supervisor(request)
        if err:
            return err
        serializer = ProductCreateUpdateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        subcategory = ProductSubcategory.objects.filter(
            pk=data['subcategory_id'],
        ).first()
        if not subcategory:
            return Response(
                {'detail': 'Sous-catégorie introuvable.'},
                status=status.HTTP_400_BAD_REQUEST,
            )
        product = Product.objects.create(
            organization=org,
            subcategory=subcategory,
            name=data['name'],
            brand=data.get('brand', ''),
            description=data.get('description', ''),
            price=data['price'],
            cost=data.get('cost'),
            is_active=data.get('is_active', True),
            is_reservable=data.get('is_reservable', False),
            min_stock_threshold=data.get('min_stock_threshold', 5),
            max_stock_threshold=data.get('max_stock_threshold', 13),
        )
        result = Product.objects.filter(pk=product.pk).select_related(
            'subcategory__category',
        ).first()
        return Response(
            ProductListSerializer(result, context={'request': request}).data,
            status=status.HTTP_201_CREATED,
        )


class ProductDetailView(APIView):
    """Détail / modification d'un produit (GET/PUT)."""
    permission_classes = [IsVendorOrCashierOrSupervisor]

    def get(self, request, pk):
        org, err = _require_supervisor(request)
        if err:
            return err
        product = Product.objects.filter(
            pk=pk, organization=org,
        ).select_related('subcategory__category').first()
        if not product:
            return Response(
                {'detail': 'Produit introuvable.'},
                status=status.HTTP_404_NOT_FOUND,
            )
        return Response(
            ProductListSerializer(product, context={'request': request}).data
        )

    def put(self, request, pk):
        org, err = _require_supervisor(request)
        if err:
            return err
        product = Product.objects.filter(
            pk=pk, organization=org,
        ).first()
        if not product:
            return Response(
                {'detail': 'Produit introuvable.'},
                status=status.HTTP_404_NOT_FOUND,
            )
        serializer = ProductCreateUpdateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        subcategory = ProductSubcategory.objects.filter(
            pk=data['subcategory_id'],
        ).first()
        if not subcategory:
            return Response(
                {'detail': 'Sous-catégorie introuvable.'},
                status=status.HTTP_400_BAD_REQUEST,
            )
        product.name = data['name']
        product.subcategory = subcategory
        product.brand = data.get('brand', '')
        product.description = data.get('description', '')
        product.price = data['price']
        product.cost = data.get('cost')
        product.is_active = data.get('is_active', True)
        product.is_reservable = data.get('is_reservable', False)
        product.min_stock_threshold = data.get('min_stock_threshold', 5)
        product.max_stock_threshold = data.get('max_stock_threshold', 13)
        product.save()
        result = Product.objects.filter(pk=product.pk).select_related(
            'subcategory__category',
        ).first()
        return Response(
            ProductListSerializer(result, context={'request': request}).data
        )


class ProductToggleActiveView(APIView):
    """Activer / désactiver un produit (POST)."""
    permission_classes = [IsVendorOrCashierOrSupervisor]

    def post(self, request, pk):
        org, err = _require_supervisor(request)
        if err:
            return err
        product = Product.objects.filter(pk=pk, organization=org).first()
        if not product:
            return Response(
                {'detail': 'Produit introuvable.'},
                status=status.HTTP_404_NOT_FOUND,
            )
        product.is_active = not product.is_active
        product.save(update_fields=['is_active', 'updated_at'])
        result = Product.objects.filter(pk=product.pk).select_related(
            'subcategory__category',
        ).first()
        return Response(
            ProductListSerializer(result, context={'request': request}).data
        )


# ═══════════════════════════════════════════════════════════════════
# ProductStock gestion
# ═══════════════════════════════════════════════════════════════════

class ProductStockUpdateView(APIView):
    """Modifier le prix ou ajuster le stock d'un ProductStock (PATCH)."""
    permission_classes = [IsVendorOrCashierOrSupervisor]

    def patch(self, request, pk):
        org, err = _require_supervisor(request)
        if err:
            return err
        ps = ProductStock.objects.filter(
            pk=pk, product__organization=org,
        ).select_related('product__subcategory__category').first()
        if not ps:
            return Response(
                {'detail': 'Stock introuvable.'},
                status=status.HTTP_404_NOT_FOUND,
            )
        serializer = ProductStockUpdateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        updated_fields = []
        if 'price' in request.data:
            ps.price = data.get('price')
            updated_fields.append('price')
        adjustment = data.get('quantity_adjustment', 0)
        if adjustment != 0:
            new_qty = Decimal(str(ps.quantity)) + Decimal(str(adjustment))
            if new_qty < 0:
                return Response(
                    {'detail': 'Le stock ne peut pas être négatif.'},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            ps.quantity = new_qty
            updated_fields.append('quantity')
        if updated_fields:
            updated_fields.append('updated_at')
            ps.save(update_fields=updated_fields)
        return Response(
            ProductStockPOSSerializer(ps, context={'request': request}).data
        )


# ═══════════════════════════════════════════════════════════════════
# Catégories
# ═══════════════════════════════════════════════════════════════════

class ProductCategoryListCreateView(APIView):
    """Liste des catégories (GET) + création (POST)."""
    permission_classes = [IsVendorOrCashierOrSupervisor]

    def get(self, request):
        org, err = _require_supervisor(request)
        if err:
            return err
        qs = ProductCategory.objects.all().order_by('name')
        serializer = ProductCategorySerializer(qs, many=True)
        return Response(serializer.data)

    def post(self, request):
        org, err = _require_supervisor(request)
        if err:
            return err
        serializer = ProductCategorySerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data, status=status.HTTP_201_CREATED)


class ProductSubcategoryListCreateView(APIView):
    """Liste des sous-catégories (GET) + création (POST)."""
    permission_classes = [IsVendorOrCashierOrSupervisor]

    def get(self, request):
        org, err = _require_supervisor(request)
        if err:
            return err
        qs = ProductSubcategory.objects.select_related('category').order_by('category__name', 'name')
        category_id = request.query_params.get('category')
        if category_id:
            qs = qs.filter(category_id=category_id)
        serializer = ProductSubcategorySerializer(qs, many=True)
        return Response(serializer.data)

    def post(self, request):
        org, err = _require_supervisor(request)
        if err:
            return err
        serializer = ProductSubcategorySerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data, status=status.HTTP_201_CREATED)


# ═══════════════════════════════════════════════════════════════════
# Réservations
# ═══════════════════════════════════════════════════════════════════


class ReservationListCreateView(APIView):
    """Liste des réservations (GET) + création (POST)."""
    permission_classes = [IsVendorOrCashierOrSupervisor]

    def get(self, request):
        org, err = _require_management_user(request)
        if err:
            return err
        try:
            qs = Reservation.objects.filter(
                card_account__organization=org,
            ).select_related(
                'store',
                'card_account',
                'sale',
            ).prefetch_related(
                'items',
                'items__product_stock',
                'items__product_stock__product',
            ).order_by('-created_at')
            status_filter = request.query_params.get('status')
            if status_filter:
                qs = qs.filter(status=status_filter)
            store_id = request.query_params.get('store')
            if store_id:
                qs = qs.filter(store_id=store_id)
            card_account_id = request.query_params.get('card_account')
            if card_account_id:
                try:
                    qs = qs.filter(card_account_id=int(card_account_id))
                except (ValueError, TypeError):
                    qs = qs.filter(card_account__card_number__iexact=card_account_id)
            if request.query_params.get('mine') == '1':
                qs = qs.filter(created_by=request.user)
            search_query = (request.query_params.get('search') or '').strip()
            if search_query:
                qs = qs.filter(
                    Q(card_account__card_number__icontains=search_query) |
                    Q(card_account__holder_name__icontains=search_query) |
                    Q(store__name__icontains=search_query) |
                    Q(notes__icontains=search_query)
                )
            paginator = _Pagination()
            page = paginator.paginate_queryset(qs, request)
            serializer = ReservationListSerializer(page, many=True)
            return paginator.get_paginated_response(serializer.data)
        except Exception:
            logger.exception('Erreur lors de la récupération des réservations')
            return Response(
                {'detail': 'Une erreur interne est survenue.'},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )

    def post(self, request):
        org, err = _require_management_user(request)
        if err:
            return err
        serializer = ReservationCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        store = Store.objects.filter(
            id=data['store_id'],
            organization=org,
        ).first()
        if not store:
            return Response(
                {'detail': 'Magasin introuvable.'},
                status=status.HTTP_400_BAD_REQUEST,
            )
        items_payload = data.get('items') or []
        if not items_payload:
            return Response({'detail': 'La réservation doit contenir au moins un item.'}, status=status.HTTP_400_BAD_REQUEST)
        try:
            reservation = None
            with transaction.atomic():
                card_account = CardAccount.objects.select_for_update().filter(id=data['card_account_id'], organization=org, is_active=True).first()
                if not card_account:
                    return Response({'detail': 'Carte introuvable ou inactive.'}, status=status.HTTP_400_BAD_REQUEST)
                reserved_for = data['reserved_for']
                now_utc = timezone.now()
                tomorrow = (now_utc + timedelta(days=1)).date()
                if reserved_for.date() == tomorrow and now_utc.hour >= 12:
                    return Response(
                        {'detail': 'Il est trop tard pour réserver pour demain (deadline 12:00 UTC).'},
                        status=status.HTTP_400_BAD_REQUEST,
                    )
                if reserved_for <= now_utc:
                    return Response(
                        {'detail': 'La date de réservation doit être dans le futur.'},
                        status=status.HTTP_400_BAD_REQUEST,
                    )
                quantities_by_stock_id = {}
                for item in items_payload:
                    stock_id = item['product_stock_id']
                    quantity = int(item['quantity'])
                    if quantity <= 0:
                        return Response({'detail': 'Quantité invalide.'}, status=status.HTTP_400_BAD_REQUEST)
                    quantities_by_stock_id[stock_id] = quantities_by_stock_id.get(stock_id, 0) + quantity
                locked_stocks = ProductStock.objects.select_for_update().select_related('product').filter(id__in=list(quantities_by_stock_id.keys()), product__organization=org, product__is_active=True, product__is_reservable=True)
                locked_by_id = {ps.id: ps for ps in locked_stocks}
                if len(locked_by_id) != len(quantities_by_stock_id):
                    return Response({'detail': 'Un ou plusieurs produits ne sont pas réservables ou sont introuvables.'}, status=status.HTTP_400_BAD_REQUEST)
                validated_items = []
                total_amount = Decimal('0')
                for stock_id, quantity in quantities_by_stock_id.items():
                    product_stock = locked_by_id.get(stock_id)
                    if product_stock is None:
                        return Response({'detail': 'Produit introuvable dans le stock.'}, status=status.HTTP_400_BAD_REQUEST)
                    if product_stock.quantity < Decimal(str(quantity)):
                        return Response({'detail': f"Stock insuffisant pour {product_stock.product.name}."}, status=status.HTTP_400_BAD_REQUEST)
                    unit_price = product_stock.effective_price
                    line_total = unit_price * Decimal(str(quantity))
                    total_amount += line_total
                    validated_items.append({'product_stock': product_stock, 'quantity': quantity, 'unit_price': unit_price, 'total_price': line_total})
                new_balance = card_account.balance - total_amount
                if new_balance < MIN_AUTHORIZED_BALANCE:
                    return Response({'detail': 'Plafond de crédit dépassé. Solde minimum autorisé: -3000.'}, status=status.HTTP_400_BAD_REQUEST)
                validate_card_daily_limit(card_account, total_amount)
                sale = Sale.objects.create(card_account=card_account, vendor=request.user, created_by=request.user, total_amount=total_amount, status='pending', store=store)
                reservation = Reservation.objects.create(store=store, card_account=card_account, reserved_for=data['reserved_for'], notes=(data.get('notes') or '').strip() or None, total_amount=total_amount, sale=sale, status='pending', created_by=request.user)
                for item in validated_items:
                    ReservationItem.objects.create(reservation=reservation, product_stock=item['product_stock'], quantity=item['quantity'], unit_price=item['unit_price'], total_price=item['total_price'])
                    SaleItem.objects.create(sale=sale, product_stock=item['product_stock'], quantity=item['quantity'], unit_price=item['unit_price'], total_price=item['total_price'])
                # Débiter la carte immédiatement (CardTransaction)
                # mais garder le statut pending — la validation (web) passera à completed.
                finalize_sale(sale)
                card_account.refresh_from_db()
        except DailyLimitExceeded as exc:
            return Response(
                {
                    'code': 'DAILY_LIMIT_EXCEEDED',
                    'detail': str(exc),
                    'limit': exc.limit,
                    'spent_today': exc.spent_today,
                    'attempted_amount': exc.attempted_amount,
                },
                status=status.HTTP_400_BAD_REQUEST,
            )
        except Exception:
            logger.exception('Erreur lors de la création de réservation')
            return Response({'detail': 'Une erreur interne est survenue.'}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
        result = Reservation.objects.filter(id=reservation.id, card_account__organization=org).select_related('store', 'card_account', 'sale').prefetch_related('items', 'items__product_stock', 'items__product_stock__product', 'sale__items', 'sale__items__product_stock', 'sale__items__product_stock__product').first()
        payload = ReservationListSerializer(result, context={'request': request}).data
        payload['new_balance'] = int(result.card_account.balance)
        return Response(payload, status=status.HTTP_201_CREATED)


class ReservationDetailView(APIView):
    """Détail d'une réservation (GET)."""
    permission_classes = [IsVendorOrCashierOrSupervisor]

    def get(self, request, pk):
        org, err = _require_management_user(request)
        if err:
            return err
        reservation = Reservation.objects.filter(
            id=pk,
            card_account__organization=org,
        ).select_related(
            'store',
            'card_account',
            'sale',
        ).prefetch_related(
            'items',
            'items__product_stock',
            'items__product_stock__product',
        ).first()
        if not reservation:
            return Response(
                {'detail': 'Réservation introuvable.'},
                status=status.HTTP_404_NOT_FOUND,
            )
        return Response(ReservationListSerializer(reservation).data)


class ReservationValidateView(APIView):
    """Valider une réservation (POST)."""
    permission_classes = [IsVendorOrCashierOrSupervisor]

    def post(self, request, pk):
        org, err = _require_management_user(request)
        if err:
            return err
        reservation = Reservation.objects.filter(
            id=pk,
            card_account__organization=org,
        ).first()
        if not reservation:
            return Response(
                {'detail': 'Réservation introuvable.'},
                status=status.HTTP_404_NOT_FOUND,
            )
        if reservation.status != 'pending':
            return Response(
                {'detail': 'Seules les réservations en attente peuvent être validées.'},
                status=status.HTTP_400_BAD_REQUEST,
            )
        reservation.status = 'completed'
        reservation.save(update_fields=['status', 'updated_at'])
        if reservation.sale:
            reservation.sale.status = 'completed'
            reservation.sale.save(update_fields=['status', 'updated_at'])
        result = Reservation.objects.filter(id=reservation.id).select_related(
            'store', 'card_account', 'sale',
        ).prefetch_related(
            'items', 'items__product_stock', 'items__product_stock__product',
        ).first()
        return Response(ReservationListSerializer(result).data)


class ReservationCancelView(APIView):
    """Annuler une réservation (POST)."""
    permission_classes = [IsVendorOrCashierOrSupervisor]

    def post(self, request, pk):
        org, err = _require_management_user(request)
        if err:
            return err
        reservation = Reservation.objects.filter(
            id=pk,
            card_account__organization=org,
        ).first()
        if not reservation:
            return Response(
                {'detail': 'Réservation introuvable.'},
                status=status.HTTP_404_NOT_FOUND,
            )
        if reservation.status != 'pending':
            return Response(
                {'detail': 'Seules les réservations en attente peuvent être annulées.'},
                status=status.HTTP_400_BAD_REQUEST,
            )
        reservation.status = 'cancelled'
        reservation.save(update_fields=['status', 'updated_at'])
        if reservation.sale:
            reservation.sale.status = 'cancelled'
            reservation.sale.save(update_fields=['status', 'updated_at'])
        result = Reservation.objects.filter(id=reservation.id).select_related(
            'store', 'card_account', 'sale',
        ).prefetch_related(
            'items', 'items__product_stock', 'items__product_stock__product',
        ).first()
        return Response(ReservationListSerializer(result).data)
