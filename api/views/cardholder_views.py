import logging
from datetime import timedelta
from decimal import Decimal

from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.pagination import PageNumberPagination
from django.db.models import Sum
from django.utils import timezone
from django.db import transaction

from cafette.context import get_current_organization, set_current_organization
from api.permissions import IsCardholder, IsVendorOrCashierOrSupervisor, _get_current_organization
from api.views.pos_views import DailyLimitExceeded, validate_card_daily_limit
from api.serializers.user_ import UserMeSerializer
from api.serializers.card_ import (
    CardAccountSerializer,
    CardRechargeListSerializer,
    CardRechargeCreateSerializer,
    CardPurchaseListSerializer,
)
from api.serializers.store_ import ProductStockPOSSerializer, ReservationListSerializer, ReservationCreateSerializer
from cards.models import CardAccount, CardRecharge, CardPurchase, RechargeReference
from cards.utils import finalize_sale
from cards.views import create_cashpay_recharge_for_api
from organizations.models import ParentProfile
from stores.models import (ProductStock, Store, Reservation, ReservationItem, Sale, SaleItem)

MIN_AUTHORIZED_BALANCE = Decimal('-3000')
from decimal import Decimal

logger = logging.getLogger(__name__)


def _get_request_card_account(request):
    """CardAccount for the request user: direct (cardholder) or first linked student (parent).
    Supports ?card_id= to select a specific child card (parent only).
    """
    if getattr(request.user, 'card_account', None):
        return request.user.card_account
    if get_current_organization() is None:
        org = _get_current_organization(request)
        if org:
            set_current_organization(org)
    parent_profile = ParentProfile.objects.filter(user=request.user).first()
    if parent_profile:
        card_id = request.query_params.get('card_id')
        if card_id:
            card = parent_profile.card_accounts.filter(pk=card_id).first()
            if card:
                return card
        return parent_profile.card_accounts.first()
    return None


def _get_request_card_accounts(request):
    """Liste des CardAccount : un seul pour cardholder, tous les enfants pour parent."""
    if getattr(request.user, 'card_account', None):
        return [request.user.card_account]
    if get_current_organization() is None:
        org = _get_current_organization(request)
        if org:
            set_current_organization(org)
    parent_profile = ParentProfile.objects.filter(user=request.user).first()
    if parent_profile:
        return list(parent_profile.card_accounts.all())
    return []


def _get_request_card_account_by_id(request, card_id):
    """CardAccount par id, avec contrôle d'accès (cardholder ou parent)."""
    if getattr(request.user, 'card_account', None):
        if str(request.user.card_account.pk) == str(card_id):
            return request.user.card_account
        return None
    if get_current_organization() is None:
        org = _get_current_organization(request)
        if org:
            set_current_organization(org)
    parent_profile = ParentProfile.objects.filter(user=request.user).first()
    if not parent_profile:
        return None
    return parent_profile.card_accounts.filter(pk=card_id).first()


class StandardResultsSetPagination(PageNumberPagination):
    page_size = 20
    page_size_query_param = 'page_size'
    max_page_size = 100


class ProfileView(APIView):
    """Profil détaillé (tous rôles : cardholder, parent, vendeur, caissier, etc.)."""
    permission_classes = [IsAuthenticated]

    def get(self, request):
        serializer = UserMeSerializer(request.user)
        return Response(serializer.data)


class CardView(APIView):
    """Ma carte : détail du CardAccount lié à l'utilisateur."""
    permission_classes = [IsCardholder]

    def get(self, request):
        card_account = _get_request_card_account(request)
        if not card_account:
            return Response(
                {'detail': 'No card account linked to this user.'},
                status=status.HTTP_404_NOT_FOUND
            )
        if card_account.organization:
            set_current_organization(card_account.organization)
        serializer = CardAccountSerializer(card_account)
        return Response(serializer.data)


class CardsListView(APIView):
    """Liste des cartes : une pour cardholder, toutes les cartes enfants pour parent."""
    permission_classes = [IsCardholder]

    def get(self, request):
        card_accounts = _get_request_card_accounts(request)
        if not card_accounts:
            return Response([], status=status.HTTP_200_OK)
        if card_accounts[0].organization:
            set_current_organization(card_accounts[0].organization)
        serializer = CardAccountSerializer(card_accounts, many=True)
        return Response(serializer.data)


class CardSummaryView(APIView):
    """Résumé financier d'une carte (crédits / débits) sur une période."""
    permission_classes = [IsCardholder]

    def get(self, request, card_id):
        period = request.query_params.get('period', 'month')
        now = timezone.now()
        if period == 'today':
            start_date = now.replace(hour=0, minute=0, second=0, microsecond=0)
        elif period == 'all_time':
            start_date = None
        else:
            start_date = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
            period = 'month'

        card_account = _get_request_card_account_by_id(request, card_id)
        if not card_account:
            return Response(
                {'detail': 'No card account linked to this user.'},
                status=status.HTTP_404_NOT_FOUND,
            )
        if card_account.organization:
            set_current_organization(card_account.organization)

        recharge_qs = CardRecharge.objects.filter(
            card_account=card_account,
            status='completed',
        )
        purchase_qs = CardPurchase.objects.filter(sale__card_account=card_account)
        if start_date is not None:
            recharge_qs = recharge_qs.filter(created_at__gte=start_date)
            purchase_qs = purchase_qs.filter(created_at__gte=start_date)

        total_credit = recharge_qs.aggregate(total=Sum('amount'))['total'] or 0
        total_debit = purchase_qs.aggregate(total=Sum('total_amount'))['total'] or 0

        currency = 'FCFA'
        if getattr(card_account, 'organization', None) and getattr(card_account.organization, 'currency', None):
            currency = card_account.organization.currency

        return Response({
            'period': period,
            'total_credit': int(total_credit or 0),
            'total_debit': int(total_debit or 0),
            'currency': currency,
        })


class RechargeListView(APIView):
    """Liste des recharges du card_account de l'utilisateur."""
    permission_classes = [IsCardholder]
    pagination_class = StandardResultsSetPagination

    def get(self, request):
        card_account = _get_request_card_account(request)
        if not card_account:
            return Response(
                {'detail': 'No card account linked to this user.'},
                status=status.HTTP_404_NOT_FOUND
            )
        if card_account.organization:
            set_current_organization(card_account.organization)
        qs = CardRecharge.objects.filter(card_account=card_account).order_by('-created_at')
        paginator = self.pagination_class()
        page = paginator.paginate_queryset(qs, request)
        serializer = CardRechargeListSerializer(page, many=True)
        return paginator.get_paginated_response(serializer.data)


class RechargeCreateView(APIView):
    """(Optionnel) Initier une recharge."""
    permission_classes = [IsCardholder]

    def post(self, request):
        card_account = _get_request_card_account(request)
        if not card_account:
            return Response(
                {'detail': 'No card account linked to this user.'},
                status=status.HTTP_404_NOT_FOUND
            )
        serializer = CardRechargeCreateSerializer(
            data=request.data,
            context={'request': request, 'card_account': card_account}
        )
        serializer.is_valid(raise_exception=True)
        instance = serializer.save()
        out = CardRechargeListSerializer(instance).data
        return Response(out, status=status.HTTP_201_CREATED)


class PurchaseListView(APIView):
    """Liste des achats (CardPurchase) du card_account."""
    permission_classes = [IsCardholder]
    pagination_class = StandardResultsSetPagination

    def get(self, request):
        card_account = _get_request_card_account(request)
        if not card_account:
            return Response(
                {'detail': 'No card account linked to this user.'},
                status=status.HTTP_404_NOT_FOUND
            )
        if card_account.organization:
            set_current_organization(card_account.organization)
        qs = CardPurchase.objects.filter(sale__card_account=card_account).order_by('-created_at')
        paginator = self.pagination_class()
        page = paginator.paginate_queryset(qs, request)
        serializer = CardPurchaseListSerializer(page, many=True)
        return paginator.get_paginated_response(serializer.data)


class OrganizationProductsView(APIView):
    """Produits de l'organisation de la carte du détenteur (lecture seule, pas d'achat)."""
    permission_classes = [IsCardholder]

    def get(self, request):
        card_account = _get_request_card_account(request)
        if not card_account:
            return Response(
                {'detail': 'No card account linked to this user.'},
                status=status.HTTP_404_NOT_FOUND
            )
        if card_account.organization:
            set_current_organization(card_account.organization)
        org = card_account.organization
        if not org:
            return Response([], status=status.HTTP_200_OK)
        qs = (
            ProductStock.objects
            .filter(product__organization=org, product__is_active=True)
            .select_related('product', 'product__subcategory', 'product__subcategory__category')
            .order_by('product__name')
        )
        reservable = request.query_params.get('reservable')
        if reservable is not None and reservable.lower() == 'true':
            qs = qs.filter(product__is_reservable=True)
        serializer = ProductStockPOSSerializer(qs, many=True, context={'request': request})
        return Response(serializer.data)


class MyOrganizationView(APIView):
    """Détails de l'organisation courante du vendeur/caissier/superviseur."""
    permission_classes = [IsVendorOrCashierOrSupervisor]

    def get(self, request):
        org = _get_current_organization(request)
        if not org:
            return Response(
                {'detail': 'Aucune organisation assignée.'},
                status=status.HTTP_404_NOT_FOUND,
            )
        set_current_organization(org)
        from stores.models import Store, ProductStock
        from cards.models import CardAccount
        stores_count = Store.objects.filter(organization=org).count()
        products_count = ProductStock.objects.filter(
            product__organization=org, product__is_active=True
        ).count()
        cards_count = CardAccount.objects.filter(organization=org, is_active=True).count()

        return Response({
            'id': str(org.id),
            'name': org.name,
            'slug': org.slug,
            'organization_type': org.organization_type,
            'email': org.email or '',
            'phone_number': org.phone_number or '',
            'address': org.address or '',
            'currency': org.currency,
            'is_active': org.is_active,
            'stores_count': stores_count,
            'products_count': products_count,
            'cards_count': cards_count,
        })


class MyOrganizationsListView(APIView):
    """Liste des organisations auxquelles l'utilisateur a accès."""
    permission_classes = [IsAuthenticated]

    def get(self, request):
        from accounts.models import UserOrganizationRole
        roles = (
            UserOrganizationRole.objects
            .filter(user=request.user)
            .select_related('organization')
        )
        data = [
            {'id': str(r.organization.id), 'name': r.organization.name}
            for r in roles if r.organization
        ]
        return Response(data)


class SwitchOrganizationView(APIView):
    """Change l'organisation courante de l'utilisateur."""
    permission_classes = [IsAuthenticated]

    def post(self, request):
        from accounts.models import UserOrganizationRole
        org_id = request.data.get('organization_id')
        if not org_id:
            return Response(
                {'detail': 'organization_id requis.'},
                status=status.HTTP_400_BAD_REQUEST,
            )
        role_obj = (
            UserOrganizationRole.objects
            .filter(user=request.user, organization_id=org_id)
            .select_related('organization')
            .first()
        )
        if not role_obj:
            return Response(
                {'detail': 'Accès refusé à cette organisation.'},
                status=status.HTTP_403_FORBIDDEN,
            )
        profile = getattr(request.user, 'profile', None)
        if profile:
            profile.current_organization = role_obj.organization
            profile.save(update_fields=['current_organization'])
        return Response({
            'id': str(role_obj.organization.id),
            'name': role_obj.organization.name,
        })


class SemoaMobilePaymentView(APIView):
    """Initier une recharge Mobile Money via Semoa (T-Money / Flooz)."""
    permission_classes = [IsCardholder]

    def post(self, request):
        card_id = request.data.get('card_id')
        if card_id:
            card_account = _get_request_card_account_by_id(request, card_id)
        else:
            card_account = _get_request_card_account(request)
        if not card_account:
            return Response(
                {'detail': 'No card account linked to this user.'},
                status=status.HTTP_404_NOT_FOUND,
            )
        amount = request.data.get('amount')
        network = request.data.get('network')
        phone = request.data.get('phone')
        if not all([amount is not None, network, phone]):
            return Response(
                {'detail': 'Missing required fields: amount, network, phone.'},
                status=status.HTTP_400_BAD_REQUEST,
            )
        try:
            result = create_cashpay_recharge_for_api(
                card_account,
                amount=int(amount),
                network=network,
                phone=str(phone).strip(),
                created_by=request.user,
            )
            return Response(result, status=status.HTTP_201_CREATED)
        except ValueError as exc:
            return Response({'detail': str(exc)}, status=status.HTTP_400_BAD_REQUEST)


def _recharge_accessible_by_user(recharge, request):
    """True if the recharge's card_account belongs to the request user (cardholder or parent)."""
    card_account = recharge.card_account
    if getattr(request.user, 'card_account', None) and request.user.card_account.pk == card_account.pk:
        return True
    parent_profile = ParentProfile.objects.filter(user=request.user).first()
    if parent_profile and parent_profile.card_accounts.filter(pk=card_account.pk).exists():
        return True
    return False


class SemoaPaymentStatusView(APIView):
    """Statut d'une recharge Semoa par identifier (réservé au détenteur/parent de la carte)."""
    permission_classes = [IsCardholder]

    def get(self, request, identifier):
        recharge_ref = RechargeReference.objects.filter(reference=identifier).select_related('card_recharge').first()
        if recharge_ref:
            recharge = recharge_ref.card_recharge
        else:
            recharge = CardRecharge.objects.filter(reference=identifier).first()
        if not recharge:
            return Response({'detail': 'Invalid reference.'}, status=status.HTTP_404_NOT_FOUND)
        if not _recharge_accessible_by_user(recharge, request):
            return Response({'detail': 'Access denied.'}, status=status.HTTP_403_FORBIDDEN)
        msg = {
            'pending': f"Payment pending for {recharge.payment_operator or 'Unknown'} {recharge.amount}",
            'completed': 'Payment completed successfully!',
            'failed': 'Payment failed.',
        }.get(recharge.status, recharge.status)
        return Response({
            'status': recharge.status,
            'message': msg,
            'amount': recharge.amount,
            'reference': recharge.reference,
            'payment_operator': recharge.payment_operator,
            'payment_phone_number': recharge.payment_phone_number,
        })


class ReservationListView(APIView):
    """Liste des réservations du détenteur/parent."""
    permission_classes = [IsCardholder]
    pagination_class = StandardResultsSetPagination

    def get(self, request):
        card_accounts = _get_request_card_accounts(request)
        if not card_accounts:
            return Response([], status=status.HTTP_200_OK)
        org = card_accounts[0].organization
        if org:
            set_current_organization(org)
        card_ids = [c.pk for c in card_accounts]
        qs = Reservation.objects.filter(
            card_account_id__in=card_ids,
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
        paginator = self.pagination_class()
        page = paginator.paginate_queryset(qs, request)
        serializer = ReservationListSerializer(page, many=True, context={'request': request})
        return paginator.get_paginated_response(serializer.data)


class ReservationCreateView(APIView):
    """Créer une réservation pour son propre compte (cardholder) ou celui de son enfant (parent)."""
    permission_classes = [IsCardholder]

    def post(self, request):
        card_account = _get_request_card_account(request)
        if not card_account:
            return Response(
                {'detail': 'No card account linked to this user.'},
                status=status.HTTP_404_NOT_FOUND,
            )
        org = card_account.organization
        if org:
            set_current_organization(org)

        data = request.data.copy()
        data['card_account_id'] = str(card_account.pk)

        serializer = ReservationCreateSerializer(data=data)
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
            return Response(
                {'detail': 'La réservation doit contenir au moins un item.'},
                status=status.HTTP_400_BAD_REQUEST,
            )
        try:
            reservation = None
            with transaction.atomic():
                card_account = CardAccount.objects.select_for_update().filter(
                    id=card_account.pk, organization=org, is_active=True
                ).first()
                if not card_account:
                    return Response(
                        {'detail': 'Carte introuvable ou inactive.'},
                        status=status.HTTP_400_BAD_REQUEST,
                    )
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
                        return Response(
                            {'detail': 'Quantité invalide.'},
                            status=status.HTTP_400_BAD_REQUEST,
                        )
                    quantities_by_stock_id[stock_id] = quantities_by_stock_id.get(stock_id, 0) + quantity
                locked_stocks = ProductStock.objects.select_for_update().select_related('product').filter(
                    id__in=list(quantities_by_stock_id.keys()),
                    product__organization=org,
                    product__is_active=True,
                    product__is_reservable=True,
                )
                locked_by_id = {ps.id: ps for ps in locked_stocks}
                if len(locked_by_id) != len(quantities_by_stock_id):
                    return Response(
                        {'detail': 'Un ou plusieurs produits ne sont pas réservables ou sont introuvables.'},
                        status=status.HTTP_400_BAD_REQUEST,
                    )
                validated_items = []
                total_amount = Decimal('0')
                for stock_id, quantity in quantities_by_stock_id.items():
                    product_stock = locked_by_id.get(stock_id)
                    if product_stock is None:
                        return Response(
                            {'detail': 'Produit introuvable dans le stock.'},
                            status=status.HTTP_400_BAD_REQUEST,
                        )
                    if product_stock.quantity < Decimal(str(quantity)):
                        return Response(
                            {'detail': f"Stock insuffisant pour {product_stock.product.name}."},
                            status=status.HTTP_400_BAD_REQUEST,
                        )
                    unit_price = product_stock.effective_price
                    line_total = unit_price * Decimal(str(quantity))
                    total_amount += line_total
                    validated_items.append({
                        'product_stock': product_stock,
                        'quantity': quantity,
                        'unit_price': unit_price,
                        'total_price': line_total,
                    })
                new_balance = card_account.balance - total_amount
                if new_balance < MIN_AUTHORIZED_BALANCE:
                    return Response(
                        {'detail': 'Plafond de crédit dépassé. Solde minimum autorisé: -3000.'},
                        status=status.HTTP_400_BAD_REQUEST,
                    )
                validate_card_daily_limit(card_account, total_amount)
                sale = Sale.objects.create(
                    card_account=card_account,
                    vendor=request.user,
                    created_by=request.user,
                    total_amount=total_amount,
                    status='pending',
                    store=store,
                )
                reservation = Reservation.objects.create(
                    store=store,
                    card_account=card_account,
                    reserved_for=data['reserved_for'],
                    notes=(data.get('notes') or '').strip() or None,
                    total_amount=total_amount,
                    sale=sale,
                    status='pending',
                    created_by=request.user,
                )
                for item in validated_items:
                    ReservationItem.objects.create(
                        reservation=reservation,
                        product_stock=item['product_stock'],
                        quantity=item['quantity'],
                        unit_price=item['unit_price'],
                        total_price=item['total_price'],
                    )
                    SaleItem.objects.create(
                        sale=sale,
                        product_stock=item['product_stock'],
                        quantity=item['quantity'],
                        unit_price=item['unit_price'],
                        total_price=item['total_price'],
                    )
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
            return Response(
                {'detail': 'Une erreur interne est survenue.'},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )
        result = Reservation.objects.filter(
            id=reservation.id,
        ).select_related(
            'store', 'card_account', 'sale',
        ).prefetch_related(
            'items', 'items__product_stock', 'items__product_stock__product',
            'sale__items', 'sale__items__product_stock', 'sale__items__product_stock__product',
        ).first()
        payload = ReservationListSerializer(result, context={'request': request}).data
        payload['new_balance'] = int(result.card_account.balance)
        return Response(payload, status=status.HTTP_201_CREATED)


class ReservationDetailView(APIView):
    """Détail d'une réservation du détenteur/parent."""
    permission_classes = [IsCardholder]

    def get(self, request, pk):
        card_accounts = _get_request_card_accounts(request)
        if not card_accounts:
            return Response(
                {'detail': 'Aucune carte liée.'},
                status=status.HTTP_404_NOT_FOUND,
            )
        card_ids = [c.pk for c in card_accounts]
        reservation = Reservation.objects.filter(
            id=pk,
            card_account_id__in=card_ids,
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
        return Response(ReservationListSerializer(reservation, context={'request': request}).data)


class ReservationCancelView(APIView):
    """Annuler une réservation en attente (détenteur/parent)."""
    permission_classes = [IsCardholder]

    def post(self, request, pk):
        card_accounts = _get_request_card_accounts(request)
        if not card_accounts:
            return Response(
                {'detail': 'Aucune carte liée.'},
                status=status.HTTP_404_NOT_FOUND,
            )
        card_ids = [c.pk for c in card_accounts]
        reservation = Reservation.objects.filter(
            id=pk,
            card_account_id__in=card_ids,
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
        return Response({'detail': 'Réservation annulée avec succès.'})
