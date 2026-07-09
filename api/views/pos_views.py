import logging
from datetime import datetime, time, timedelta
from typing import Optional
from uuid import UUID

from django.db import transaction
from django.db.models import Count, Sum, Q
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status
from rest_framework.pagination import PageNumberPagination

from rest_framework.permissions import IsAuthenticated

from api.permissions import IsVendorOrCashierOrSupervisor, _get_current_organization, _get_current_role
from api.user_display import get_user_display_name
from api.serializers.store_ import ProductStockPOSSerializer, SaleListSerializer
from cafette.context import set_current_organization
from cafette.utils.text_normalization import normalize_search_text
from cards.models import CardAccount, CardPurchase, CardPurchaseItem, CardRecharge, CardTransaction
from cards.utils import sync_sale_transaction
from stores.models import ProductStock, Sale, SaleItem
from stores.sale_status import (
    active_sales_q,
    sale_notes_indicate_canceled,
    sale_status_is_canceled,
)
from stores.views import finalize_sale
from organizations.models import Classroom


logger = logging.getLogger("cafette.pos")
PRIMARY_PURCHASE_LIMIT = 900


def _append_sale_cancel_note(existing_notes, actor: str, when: datetime) -> str:
    line = f"[ANNULÉE le {when.strftime('%Y-%m-%d %H:%M')} par {actor}]"
    base = (existing_notes or '').strip()
    return f'{base}\n{line}'.strip() if base else line
PURCHASE_LIMIT_LEVEL = {
    Classroom.EducationLevel.PRESCHOOL,
    Classroom.EducationLevel.PRIMARY,
}
RECHARGE_STATUT_TERMINE = "completed"


class DailyLimitExceeded(ValueError):
    def __init__(self, message, *, limit, spent_today, attempted_amount):
        super().__init__(message)
        self.limit = float(limit)
        self.spent_today = float(spent_today)
        self.attempted_amount = float(attempted_amount)
        self.projected_spent = float(spent_today + attempted_amount)
        self.remaining_allowed = float(max(0, limit - spent_today))


def _get_card_daily_debit_total(card_account):
    if not card_account:
        return 0
    today = timezone.localdate()
    total = (
        CardTransaction.objects
        .filter(
            card_account=card_account,
            transaction_type=CardTransaction.TransactionType.DEBIT,
            reference__startswith="Sale #",
            created_at__date=today,
        )
        .aggregate(total=Sum("amount"))
        .get("total")
    )
    return total or 0


def validate_card_daily_limit(card_account, amount):
    daily_limit = getattr(card_account, "daily_limit", None)
    if daily_limit is None:
        return
    spent_today = _get_card_daily_debit_total(card_account)
    projected_spent = float(spent_today) + float(amount)
    if projected_spent > float(daily_limit):
        message = (
            "Plafond quotidien dépassé. "
            "Total déjà dépensé aujourd'hui: "
            f"{int(spent_today)} FCFA."
        )
        raise DailyLimitExceeded(
            message,
            limit=float(daily_limit),
            spent_today=float(spent_today),
            attempted_amount=float(amount),
        )


def _get_card_daily_spent(card_account):
    if not card_account.holder_type:
        return 0

    if card_account.holder_type.lower() != "student":
        return 0

    today = timezone.localdate()
    total = (
        Sale.objects
        .filter(card_account=card_account, created_at__date=today)
        .aggregate(total=Sum('total_amount'))
        .get('total')
    )

    return total or 0


def _resolve_student_level(card_account):
    student = getattr(card_account, "student", None)
    if not student:
        return None
    classroom = getattr(student, "classroom", None)
    if not classroom:
        return None
    return classroom.education_level


def _parse_iso_date(date_str, label):
    try:
        return datetime.strptime(date_str, "%Y-%m-%d").date()
    except ValueError as exc:
        raise ValueError(f"{label} doit être au format YYYY-MM-DD.") from exc


def _local_day_bounds(day):
    tz = timezone.get_current_timezone()
    start = timezone.localtime(
        timezone.make_aware(datetime.combine(day, time.min), tz)
    )
    end = start + timedelta(days=1)
    return start, end


class CardByQrView(APIView):
    """Résolution carte par qr_hash pour le vendeur / caissier (scan client)."""
    permission_classes = [IsAuthenticated]

    def get(self, request):
        import logging
        logger = logging.getLogger("cafette.pos")

        print("\n========== CARD QR SCAN START ==========")

        # -------------------------
        # USER + ROLE
        # -------------------------
        role = _get_current_role(request)
        print(f"[STEP 1] User: {request.user}")
        print(f"[STEP 1] Role detected: {role}")

        if request.user.is_superuser or request.user.is_platform_admin:
            role = 'admin'

        if role not in ("vendor", "cashier", "supervisor", "admin", "super_admin"):
            print(f"[ERROR] Role '{role}' NOT allowed to scan cards")
            logger.warning("[CardByQr] DENIED role=%s", role)

            return Response(
                {
                    "detail": "Rôle vendeur, caissier ou superviseur requis pour scanner une carte."
                },
                status=status.HTTP_403_FORBIDDEN,
            )

        print("[SUCCESS] Role authorized")

        # -------------------------
        # ORGANIZATION
        # -------------------------
        org = _get_current_organization(request)

        print(f"[STEP 2] Organization detected: {org}")
        print(f"[STEP 2] Organization ID: {getattr(org, 'id', None)}")

        if not org:
            print("[ERROR] User has NO organization assigned")

            return Response(
                {
                    "detail": "Aucune organisation assignée. Assignez-vous à une organisation."
                },
                status=status.HTTP_403_FORBIDDEN,
            )

        print("[SUCCESS] Organization validated")

        set_current_organization(org)

        # -------------------------
        # QR HASH
        # -------------------------
        qr_hash = request.query_params.get("qr_hash", "").strip()

        print(f"[STEP 3] qr_hash received: '{qr_hash}'")
        print(f"[STEP 3] qr_hash length: {len(qr_hash)}")

        if not qr_hash:
            print("[ERROR] qr_hash missing in request")

            return Response(
                {"detail": "qr_hash query parameter required."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        print("[SUCCESS] qr_hash present")

        # -------------------------
        # FIND CARD
        # -------------------------
        print("[STEP 4] Searching active card...")

        card = CardAccount.objects.filter(
            qr_hash=qr_hash,
            is_active=True,
        ).first()

        if not card:
            print("[WARNING] No ACTIVE card found")

            # Debug: check without tenant filtering
            from django.db.models import QuerySet

            raw_qs = QuerySet(model=CardAccount).filter(qr_hash=qr_hash)
            raw_card = raw_qs.first()

            if raw_card:
                print("\n[DEBUG] Card exists but filtered by TenantManager")
                print(f"Card ID: {raw_card.id}")
                print(f"is_active: {raw_card.is_active}")
                print(f"Card organization: {raw_card.organization_id}")
                print(f"Current organization: {org.id}")
                print(f"Same org?: {str(raw_card.organization_id) == str(org.id)}\n")

                logger.warning(
                    "[CardByQr] card EXISTS but filtered by tenant manager"
                )
            else:
                print("[ERROR] No card in database with this qr_hash")

                logger.warning(
                    '[CardByQr] NO card in DB with qr_hash="%s"', qr_hash
                )

            print("========== CARD QR SCAN FAILED ==========\n")

            return Response(
                {
                    "detail": (
                        "Carte introuvable ou inactive. "
                        "Vérifiez que la carte est active et appartient à votre organisation."
                    )
                },
                status=status.HTTP_404_NOT_FOUND,
            )

        # -------------------------
        # SUCCESS
        # -------------------------
        print("\n[SUCCESS] CARD FOUND")
        print(f"Card ID: {card.id}")
        print(f"Balance: {card.balance}")
        print(f"Holder: {card.holder_first_name} {card.holder_last_name}")
        print("========== CARD QR SCAN SUCCESS ==========\n")

        logger.info(
            "[CardByQr] FOUND card=%s balance=%s holder=%s %s",
            card.id,
            card.balance,
            card.holder_first_name,
            card.holder_last_name,
        )

        # -------------------------
        # BUSINESS LOGIC (FIXED)
        # -------------------------
        student_level = _resolve_student_level(card)
        today_spent = _get_card_daily_debit_total(card)

        holder_type = (card.holder_type or "").lower()
        is_student = holder_type == "student"

        is_limited_student = (
            is_student and student_level in PURCHASE_LIMIT_LEVEL
        )

        is_primary_student = (
            is_student
            and student_level == Classroom.EducationLevel.PRIMARY
        )

        # -------------------------
        # RESPONSE
        # -------------------------
        return Response(
            {
                "id": str(card.id),
                "balance": card.balance,
                "card_number": card.card_number or "",
                "holder_first_name": card.holder_first_name or "",
                "holder_last_name": card.holder_last_name or "",
                "user_id": str(card.user_id) if card.user_id else None,

                # Core identity
                "holder_type": holder_type,
                "student_level": student_level,

                # Logic flags
                "is_student": is_student,
                "is_limited_student": is_limited_student,
                "is_primary_student": is_primary_student,

                # Spending info
                "spent_today": float(today_spent),
                "daily_limit": float(card.daily_limit) if card.daily_limit is not None else None,
                "remaining_limit": (
                    max(0, float(card.daily_limit) - float(today_spent))
                    if card.daily_limit is not None else None
                ),
                "limit_applies": (
                    card.daily_limit is not None or is_limited_student
                ),
            }
        )


class StandardResultsSetPagination(PageNumberPagination):
    page_size = 20
    page_size_query_param = 'page_size'
    max_page_size = 100


class ProductStockListView(APIView):
    """Liste produits avec stock pour le POS (organisation courante)."""
    permission_classes = [IsVendorOrCashierOrSupervisor]

    def get(self, request):
        org = _get_current_organization(request)
        if not org:
            return Response(
                {'detail': 'No current organization.'},
                status=status.HTTP_403_FORBIDDEN
            )
        set_current_organization(org)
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


def validate_student_daily_limit(card_account, student_level, spent_today, amount):
    """
    Raises ValueError if the student exceeds allowed daily spending.
    """
    if not card_account.holder_type:
        return

    is_student = card_account.holder_type.lower() == "student"
    is_limited_level = student_level in PURCHASE_LIMIT_LEVEL

    if not (is_student and is_limited_level):
        return

    projected_spent = spent_today + amount

    if projected_spent > PRIMARY_PURCHASE_LIMIT:
        message = (
            "Plafond quotidien de 900 FCFA dépassé. "
            "Total déjà dépensé aujourd'hui: "
            f"{int(spent_today)} FCFA."
        )
        raise DailyLimitExceeded(
            message,
            limit=PRIMARY_PURCHASE_LIMIT,
            spent_today=spent_today,
            attempted_amount=amount,
        )


class CheckoutView(APIView):
    """Enregistrer une vente (équivalent sale_checkout)."""
    permission_classes = [IsVendorOrCashierOrSupervisor]

    def post(self, request):
        org = _get_current_organization(request)
        if not org:
            return Response(
                {'detail': 'No current organization.'},
                status=status.HTTP_403_FORBIDDEN,
            )

        set_current_organization(org)

        card_account_id = request.data.get('card_account_id')
        items = request.data.get('items', [])

        if not card_account_id or not items:
            return Response(
                {'detail': 'Invalid payload: card_account_id and items required.'},
                status=status.HTTP_400_BAD_REQUEST
            )

        card_account = get_object_or_404(
            CardAccount,
            pk=card_account_id,
            organization=org,
            is_active=True,
        )

        spent_today_before = _get_card_daily_debit_total(card_account)

        try:
            # ✅ STEP 1: Calculate total BEFORE transaction
            total = 0
            validated_items = []

            requested = []
            requested_ids = []
            for item in items:
                product_stock_id = item.get('product_stock_id')
                if not product_stock_id:
                    continue
                quantity = int(item.get('quantity', 0))

                if quantity <= 0:
                    continue
                requested.append((product_stock_id, quantity))
                requested_ids.append(product_stock_id)

            if not requested:
                return Response(
                    {'detail': 'Total amount must be greater than zero.'},
                    status=status.HTTP_400_BAD_REQUEST
                )

            product_stocks = (
                ProductStock.objects
                .filter(
                    id__in=requested_ids,
                    product__organization=org,
                    product__is_active=True,
                )
                .select_related("product")
            )
            product_stock_by_id = {str(ps.id): ps for ps in product_stocks}

            for product_stock_id, quantity in requested:
                product_stock = product_stock_by_id.get(str(product_stock_id))
                if not product_stock:
                    return Response(
                        {'detail': f'Invalid product_stock_id: {product_stock_id}'},
                        status=status.HTTP_400_BAD_REQUEST,
                    )

                line_total = product_stock.effective_price * quantity
                total += line_total

                validated_items.append({
                    "product_stock": product_stock,
                    "quantity": quantity,
                    "unit_price": product_stock.effective_price,
                    "total_price": line_total,
                })

            if total <= 0:
                return Response(
                    {'detail': 'Total amount must be greater than zero.'},
                    status=status.HTTP_400_BAD_REQUEST
                )

            # ✅ STEP 2: Validate BEFORE creating sale
            validate_card_daily_limit(card_account, total)

            # ✅ STEP 3: Create sale ONLY if valid
            with transaction.atomic():
                sale = Sale.objects.create(
                    card_account=card_account,
                    vendor=request.user,
                    created_by=request.user,
                    total_amount=total,
                )

                for item in validated_items:
                    SaleItem.objects.create(
                        sale=sale,
                        product_stock=item["product_stock"],
                        quantity=item["quantity"],
                        unit_price=item["unit_price"],
                        total_price=item["total_price"],
                    )

                finalize_sale(sale)

            card_account.refresh_from_db()

            return Response({
                'success': True,
                'sale_id': str(sale.id),
                'total': float(total),
                'new_balance': int(card_account.balance),
                'spent_today': float(spent_today_before + total),
            }, status=status.HTTP_201_CREATED)

        except DailyLimitExceeded as exc:
            return Response(
                {
                    'code': 'DAILY_LIMIT_EXCEEDED',
                    'message': "Plafond journalier atteint.",
                    'detail': str(exc),
                    'details': {
                        'limit': exc.limit,
                        'spent_today': exc.spent_today,
                        'attempted_amount': exc.attempted_amount,
                        'projected_spent': exc.projected_spent,
                        'remaining_allowed': exc.remaining_allowed,
                    },
                },
                status=status.HTTP_400_BAD_REQUEST,
            )
        except Exception as e:
            return Response(
                {'detail': str(e)},
                status=status.HTTP_400_BAD_REQUEST
            )


class SaleListView(APIView):
    """Liste des ventes (optionnel filtre date=YYYY-MM-DD)."""
    permission_classes = [IsVendorOrCashierOrSupervisor]
    pagination_class = StandardResultsSetPagination

    def get(self, request):
        org = _get_current_organization(request)
        if not org:
            return Response(
                {'detail': 'No current organization.'},
                status=status.HTTP_403_FORBIDDEN,
            )
        set_current_organization(org)
        role = _get_current_role(request)
        if role in ('supervisor', 'admin', 'super_admin'):
            qs = Sale.objects.filter(card_account__organization=org).order_by('-created_at')
        else:
            qs = Sale.objects.filter(vendor=request.user).order_by('-created_at')
        card_number_raw = (request.query_params.get('card_account_number') or '').strip()
        if card_number_raw:
            card_number_normalized = card_number_raw.replace('-', '').upper()
            qs = qs.filter(card_account__card_number__iexact=card_number_normalized)
        date_str = request.query_params.get('date')
        date_from = request.query_params.get('date_from')
        date_to = request.query_params.get('date_to')
        today_flag = request.query_params.get('today') == '1'
        summary_date: Optional[str] = None
        try:
            if date_str:
                target_date = _parse_iso_date(date_str, 'date')
                start_dt, end_dt = _local_day_bounds(target_date)
                qs = qs.filter(created_at__gte=start_dt, created_at__lt=end_dt)
                summary_date = target_date.isoformat()
            elif today_flag and not date_from and not date_to:
                target_date = timezone.localdate()
                start_dt, end_dt = _local_day_bounds(target_date)
                qs = qs.filter(created_at__gte=start_dt, created_at__lt=end_dt)
                summary_date = target_date.isoformat()
            if date_from:
                start_date = _parse_iso_date(date_from, 'date_from')
                start_dt, _ = _local_day_bounds(start_date)
                qs = qs.filter(created_at__gte=start_dt)
            if date_to:
                end_date = _parse_iso_date(date_to, 'date_to')
                _, end_dt = _local_day_bounds(end_date)
                qs = qs.filter(created_at__lt=end_dt)
        except ValueError as exc:
            return Response({'detail': str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        search = (request.query_params.get('search') or '').strip()
        if search:
            normalized_search = normalize_search_text(search)
            initial_results = qs.filter(
                Q(card_account__holder_first_name__icontains=search)
                | Q(card_account__holder_last_name__icontains=search)
                | Q(card_account__card_number__icontains=search)
            )

            # Si la recherche normalisée est différente, chercher avec normalisation
            if normalized_search != search.lower():
                all_sales = qs.all()
                normalized_ids = [
                    sale.id for sale in all_sales
                    if sale.card_account and (
                        (normalized_search in normalize_search_text(sale.card_account.holder_first_name or '')) or
                        (normalized_search in normalize_search_text(sale.card_account.holder_last_name or '')) or
                        (normalized_search in normalize_search_text(sale.card_account.card_number or ''))
                    )
                ]
                qs = qs.filter(Q(id__in=initial_results) | Q(id__in=normalized_ids)).distinct()
            else:
                qs = initial_results
        min_amount_raw = request.query_params.get('min_amount')
        max_amount_raw = request.query_params.get('max_amount')

        def _parse_amount(raw_value, label):
            if not raw_value:
                return None
            try:
                value = float(raw_value)
            except (TypeError, ValueError):
                raise ValueError(f"{label} must be numeric.")
            if value < 0:
                raise ValueError(f"{label} must be >= 0.")
            return value

        try:
            min_amount = _parse_amount(min_amount_raw, 'min_amount')
            max_amount = _parse_amount(max_amount_raw, 'max_amount')
        except ValueError as exc:
            return Response({'detail': str(exc)}, status=status.HTTP_400_BAD_REQUEST)

        if min_amount is not None and max_amount is not None and min_amount > max_amount:
            return Response(
                {'detail': 'min_amount must be <= max_amount.'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        if min_amount is not None:
            qs = qs.filter(total_amount__gte=min_amount)
        if max_amount is not None:
            qs = qs.filter(total_amount__lte=max_amount)

        qs = qs.select_related('card_account').prefetch_related('items', 'items__product_stock', 'items__product_stock__product')
        paginator = self.pagination_class()
        page = paginator.paginate_queryset(qs, request)
        serializer = SaleListSerializer(page, many=True)
        response = paginator.get_paginated_response(serializer.data)
        response.data['filtered_date'] = summary_date or ''
        return response


class SaleDeleteView(APIView):
    """Permet à un superviseur / admin de supprimer une vente et de recréditer la carte."""
    permission_classes = [IsVendorOrCashierOrSupervisor]

    def delete(self, request, sale_id):
        org = _get_current_organization(request)
        if not org:
            return Response({'detail': 'No current organization.'}, status=status.HTTP_403_FORBIDDEN)
        role = _get_current_role(request)
        if role not in ('supervisor', 'admin', 'super_admin'):
            return Response({'detail': 'Seul un superviseur ou admin peut supprimer une vente.'}, status=status.HTTP_403_FORBIDDEN)
        set_current_organization(org)
        sale = get_object_or_404(
            Sale.objects.select_related('card_account'),
            id=sale_id,
            card_account__organization=org,
        )

        # Check if already canceled by transaction
        from cards.models import CardTransaction
        cancel_reference = f"CANCEL-SALE-{sale.id}"
        existing_cancel_tx = CardTransaction.objects.filter(
            reference=cancel_reference,
            transaction_type=CardTransaction.TransactionType.CREDIT
        ).exists()
        
        if existing_cancel_tx:
            return Response(
                {'detail': 'Cette vente a déjà été annulée.'},
                status=status.HTTP_400_BAD_REQUEST
            )
        card = sale.card_account
        try:
            with transaction.atomic():
                total = sale.total_amount
                current_balance = card.balance
                
                # IMPORTANT: Check if deletion would create issues (though less critical for credits)
                # This is mainly for logging and monitoring since credits don't create negative balances
                new_balance = current_balance + total
                
                # SEULEMENT créer la transaction (le signal fait le reste)
                cancel_reference = f"CANCEL-SALE-{sale.id}"
                CardTransaction.objects.create(
                    reference=cancel_reference,
                    card_account=card,
                    transaction_type=CardTransaction.TransactionType.CREDIT,
                    amount=total,
                    description=f"Suppression vente #{sale.id} - {card.card_number}",
                )
                
                # Le signal met automatiquement à jour le solde
                
                sale.delete()
                logger.info('[SaleDelete] sale=%s amount=%s by=%s', sale_id, total, request.user)
        except Exception as exc:
            logger.error('[SaleDelete] FAIL sale=%s error=%s', sale_id, exc)
            return Response({'detail': str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        return Response({'success': True, 'sale_id': str(sale_id), 'refunded_amount': float(total or 0)}, status=status.HTTP_200_OK)


class PosSalesStatsView(APIView):
    """Stats ventes du vendeur pour une date (défaut: jour courant)."""
    permission_classes = [IsVendorOrCashierOrSupervisor]

    def get(self, request):
        org = _get_current_organization(request)
        if not org:
            return Response(
                {'detail': 'No current organization.'},
                status=status.HTTP_403_FORBIDDEN,
            )
        set_current_organization(org)
        date_str = request.query_params.get('date')
        if date_str:
            try:
                target_date = _parse_iso_date(date_str, 'date')
            except ValueError as exc:
                return Response({'detail': str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        else:
            target_date = timezone.localdate()
        start_dt, end_dt = _local_day_bounds(target_date)
        role = _get_current_role(request)
        if role in ('supervisor', 'admin', 'super_admin'):
            qs = Sale.objects.filter(card_account__organization=org).filter(
                created_at__gte=start_dt,
                created_at__lt=end_dt,
            )
        else:
            qs = Sale.objects.filter(vendor=request.user).filter(
                created_at__gte=start_dt,
                created_at__lt=end_dt,
            )
        agg = qs.aggregate(count=Count('id'), total_amount=Sum('total_amount'))
        total = agg['total_amount']
        return Response({
            'date': target_date.isoformat(),
            'count': agg['count'] or 0,
            'total_amount': float(total) if total is not None else 0,
        })


class SupervisorStatsView(APIView):
    """Agrège les ventes et recharges sur une période pour un superviseur."""
    permission_classes = [IsVendorOrCashierOrSupervisor]

    def get(self, request):
        org = _get_current_organization(request)
        if not org:
            return Response(
                {'detail': 'Aucune organisation assignée.'},
                status=status.HTTP_403_FORBIDDEN,
            )
        set_current_organization(org)

        now = timezone.now()
        period_param = (request.query_params.get('period') or 'today').strip().lower()
        start_str = (request.query_params.get('start_date') or '').strip()
        end_str = (request.query_params.get('end_date') or '').strip()
        try:
            start_dt, end_dt, resolved_period = self._resolve_period(now, period_param, start_str, end_str)
        except ValueError as exc:
            return Response({'detail': str(exc)}, status=status.HTTP_400_BAD_REQUEST)

        role = _get_current_role(request)
        user_param = (request.query_params.get('user_id') or '').strip()
        target_user_id = None

        if role not in ('supervisor', 'admin', 'super_admin'):
            target_user_id = request.user.id
        elif user_param:
            try:
                target_user_id = UUID(user_param)
            except ValueError:
                return Response({'detail': 'user_id doit être un UUID valide.'}, status=status.HTTP_400_BAD_REQUEST)

        sales_qs = (
            Sale.objects
            .filter(
                card_account__organization=org,
                created_at__gte=start_dt,
                created_at__lt=end_dt,
            )
        ).filter(active_sales_q())
        if target_user_id:
            sales_qs = sales_qs.filter(vendor_id=target_user_id)
        sales_totals = sales_qs.aggregate(count=Count('id'), total=Sum('total_amount'))

        recharges_qs = CardRecharge.objects.filter(
            card_account__organization=org,
            status=RECHARGE_STATUT_TERMINE,
            created_at__gte=start_dt,
            created_at__lt=end_dt,
        )
        if target_user_id:
            recharges_qs = recharges_qs.filter(created_by_id=target_user_id)
        recharges_totals = recharges_qs.aggregate(count=Count('id'), total=Sum('amount'))

        payload = {
            'period': {
                'type': resolved_period,
                'start': start_dt.isoformat(),
                'end': end_dt.isoformat(),
            },
            'filters': {
                'user_id': str(target_user_id) if target_user_id else '',
                'role': role or '',
            },
            'sales': {
                'count': sales_totals.get('count') or 0,
                'total': float(sales_totals.get('total') or 0),
            },
            'recharges': {
                'count': recharges_totals.get('count') or 0,
                'total': float(recharges_totals.get('total') or 0),
            },
        }
        return Response(payload)

    def _resolve_period(self, now, period, start_str, end_str):
        today_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
        if period in ('', 'today'):
            return today_start, today_start + timedelta(days=1), 'today'
        if period == 'week':
            week_start = today_start - timedelta(days=today_start.weekday())
            return week_start, week_start + timedelta(days=7), 'week'
        if period == 'month':
            month_start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
            if month_start.month == 12:
                next_month = month_start.replace(year=month_start.year + 1, month=1)
            else:
                next_month = month_start.replace(month=month_start.month + 1)
            return month_start, next_month, 'month'
        if period == 'custom':
            if not start_str:
                raise ValueError('start_date est requis pour period=custom.')
            start_date = _parse_iso_date(start_str, 'start_date')
            end_date_input = end_str or start_str
            end_date = _parse_iso_date(end_date_input, 'end_date')
            start_dt = timezone.make_aware(datetime.combine(start_date, time.min))
            end_dt = timezone.make_aware(datetime.combine(end_date, time.min)) + timedelta(days=1)
            if end_dt <= start_dt:
                raise ValueError('end_date doit être postérieur à start_date.')
            return start_dt, end_dt, 'custom'
        raise ValueError('period doit être "today", "week", "month" ou "custom".')


class UpdateSaleView(APIView):
    """
    Permet de modifier une vente et recalculer son total
    """

    def patch(self, request, sale_id):

        org = _get_current_organization(request)

        if not org:
            return Response(
                {"detail": "Organisation non trouvée"},
                status=status.HTTP_403_FORBIDDEN,
            )

        set_current_organization(org)

        sale = get_object_or_404(
            Sale.objects.select_related("card_account"),
            id=sale_id,
            card_account__organization=org,
        )

        items_data = request.data.get("items", [])
        notes = request.data.get("notes")

        card = sale.card_account

        old_total = sale.total_amount
        previous_balance = card.balance

        try:
            purchase: CardPurchase | None
            try:
                purchase = sale.card_purchase
            except CardPurchase.DoesNotExist:
                purchase = None

            with transaction.atomic():

                if notes is not None:
                    sale.notes = notes
                    sale.save(update_fields=["notes"])

                # supprimer anciens items et leur reflet carte
                if purchase is not None:
                    CardPurchaseItem.objects.filter(purchase=purchase).delete()
                sale.items.all().delete()

                created_items = []

                for item in items_data:

                    product_stock = get_object_or_404(
                        ProductStock,
                        id=item["product_stock_id"],
                        organization=org,
                    )

                    quantity = int(item.get("quantity", 1))

                    unit_price = product_stock.effective_price
                    total_price = unit_price * quantity

                    sale_item = SaleItem.objects.create(
                        sale=sale,
                        product_stock=product_stock,
                        quantity=quantity,
                        unit_price=unit_price,
                        total_price=total_price,
                    )

                    created_items.append(sale_item)

                if purchase is not None:
                    for sale_item in created_items:
                        CardPurchaseItem.objects.create(
                            purchase=purchase,
                            sale_item=sale_item,
                        )

                # recalcul du total
                sale.recalculate_total()

                new_total = sale.total_amount

                # ajuster solde carte
                delta = new_total - old_total

                if delta > 0 and sale.created_at.date() == timezone.localdate():
                    validate_card_daily_limit(card, delta)

                if delta != 0:
                    # IMPORTANT: Prevent negative balance beyond -3000 limit
                    new_balance = card.balance - delta
                    
                    if new_balance < -3000:
                        return Response({
                            'detail': f'Impossible de modifier cette vente : le solde deviendrait inférieur à -3000 FCFA ({new_balance} FCFA). Solde actuel: {card.balance} FCFA, Ancien total: {old_total} FCFA, Nouveau total: {new_total} FCFA.',
                            'current_balance': int(card.balance),
                            'old_total': int(old_total),
                            'new_total': int(new_total),
                            'resulting_balance': new_balance
                        }, status=status.HTTP_400_BAD_REQUEST)
                    
                    card.balance = new_balance
                    card.save(update_fields=["balance"])

                # sync transaction
                transaction_synced = True
                try:
                    sync_sale_transaction(sale)
                except CardTransaction.DoesNotExist:
                    # La transaction n'existe pas, on continue sans synchroniser
                    transaction_synced = False
                    logger.warning(
                        "[SaleUpdate] CardTransaction not found for sale=%s, skipping sync",
                        sale.id
                    )

                logger.info(
                    "[SaleUpdate] sale=%s old=%s new=%s balance=%s",
                    sale.id,
                    old_total,
                    new_total,
                    card.balance,
                )

        except Exception as exc:

            logger.error("[SaleUpdate] FAIL %s", exc)

            return Response(
                {"detail": str(exc)},
                status=status.HTTP_400_BAD_REQUEST,
            )

        return Response(
            {
                "success": True,
                "sale_id": str(sale.id),
                "old_total": float(old_total),
                "new_total": float(new_total),
                "amount_delta": float(new_total - old_total),
                "previous_balance": float(previous_balance),
                "new_balance": float(card.balance),
                "items_count": len(created_items),
                "transaction_synced": transaction_synced,
                "message": "Vente mise à jour avec succès" + 
                         ("" if transaction_synced else 
                          " (transaction historique non synchronisée)"),
            }
        )


class SaleCancelView(APIView):
    """Permet à un superviseur / admin d'annuler une vente et de recréditer la carte."""
    permission_classes = [IsVendorOrCashierOrSupervisor]

    def post(self, request, sale_id):
        org = _get_current_organization(request)
        if not org:
            return Response(
                {'detail': 'No current organization.'},
                status=status.HTTP_403_FORBIDDEN
            )

        role = _get_current_role(request)
        if request.user.is_superuser or request.user.is_platform_admin:
            role = 'admin'

        if role not in ('supervisor', 'admin', 'super_admin'):
            return Response(
                {'detail': 'Seul un superviseur ou admin peut annuler une vente.'},
                status=status.HTTP_403_FORBIDDEN
            )

        set_current_organization(org)

        sale = get_object_or_404(
            Sale.all_objects.select_related('card_account'),  # Utiliser all_objects pour trouver les soft-deleted
            id=sale_id,
            card_account__organization=org,
        )

        # Check if already canceled (transaction check)
        from cards.models import CardTransaction
        cancel_reference = f"CANCEL-SALE-{sale.id}"
        existing_cancel_tx = CardTransaction.objects.filter(
            reference=cancel_reference,
            transaction_type=CardTransaction.TransactionType.CREDIT
        ).exists()
        
        if existing_cancel_tx:
            return Response(
                {'detail': 'Cette vente a déjà été annulée.'},
                status=status.HTTP_400_BAD_REQUEST
            )

        if sale_status_is_canceled(sale.status) or sale_notes_indicate_canceled(sale.notes):
            return Response(
                {'detail': 'Cette vente a déjà été annulée.'},
                status=status.HTTP_400_BAD_REQUEST
            )

        card = sale.card_account
        total = sale.total_amount  # Déclarer total avant le try

        try:
            with transaction.atomic():
                total = sale.total_amount
                current_balance = card.balance
                
                # IMPORTANT: Check if cancellation would create issues (though less critical for credits)
                # This is mainly for logging and monitoring since credits don't create negative balances
                new_balance = current_balance + total
                
                # SEULEMENT créer la transaction (le signal fait le reste)
                cancel_reference = f"CANCEL-SALE-{sale.id}"
                CardTransaction.objects.create(
                    reference=cancel_reference,
                    card_account=card,
                    transaction_type=CardTransaction.TransactionType.CREDIT,
                    amount=total,
                    description=f"Annulation vente #{sale.id} - {card.card_number}",
                )
                
                # Le signal met automatiquement à jour le solde

                actor = get_user_display_name(request.user)
                canceled_at_dt = timezone.now()
                sale.status = 'cancelled'
                sale.notes = _append_sale_cancel_note(
                    sale.notes,
                    actor,
                    canceled_at_dt,
                )

                update_fields = ['status', 'notes', 'updated_at']
                if hasattr(sale, 'canceled_by_name'):
                    sale.canceled_by_name = actor
                    update_fields.append('canceled_by_name')
                if hasattr(sale, 'canceled_at'):
                    sale.canceled_at = canceled_at_dt
                    update_fields.append('canceled_at')

                sale.save(update_fields=update_fields)

                logger.info(
                    '[SaleCancel] sale=%s amount=%s canceled_by=%s',
                    sale_id,
                    total,
                    actor,
                )

        except Exception as exc:
            logger.error('[SaleCancel] FAIL sale=%s error=%s', sale_id, exc)
            return Response(
                {'detail': str(exc)},
                status=status.HTTP_400_BAD_REQUEST
            )

        # Get cardholder name
        cardholder_name = None
        if hasattr(card, 'holder_first_name') and hasattr(card, 'holder_last_name'):
            first = getattr(card, 'holder_first_name', '') or ''
            last = getattr(card, 'holder_last_name', '') or ''
            cardholder_name = f'{first} {last}'.strip() if first or last else None

        actor = get_user_display_name(request.user)

        # Refresh card to get new balance after signal
        card.refresh_from_db()

        return Response(
            {
                'success': True,
                'sale_id': str(sale_id),
                'refunded_amount': float(total or 0),
                'new_balance': float(card.balance or 0),
                'cardholder_name': cardholder_name,
                'canceled_by': actor,
                'canceled_at': timezone.now().isoformat(),
            },
            status=status.HTTP_200_OK
        )
