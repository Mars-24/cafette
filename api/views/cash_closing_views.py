from datetime import datetime

from django.db import transaction
from django.db.models import Sum
from django.utils import timezone
from rest_framework.pagination import PageNumberPagination
from rest_framework.response import Response
from rest_framework import status
from rest_framework.views import APIView

from api.permissions import (
    IsVendorOrCashierOrSupervisor,
    _get_current_organization,
    _get_current_role,
)
from cafette.context import set_current_organization
from cards.models import CardRecharge
from stores.models import CashClosing, CashClosingItem, Sale

from api.serializers.cash_closing_ import (
    CashClosingCreateSerializer,
    CashClosingSerializer,
)


class _Pagination(PageNumberPagination):
    page_size = 20
    page_size_query_param = 'page_size'
    max_page_size = 100


def _require_supervisor(request):
    organization = _get_current_organization(request)
    if not organization:
        return None, Response(
            {'detail': 'Aucune organisation assignée.'},
            status=status.HTTP_403_FORBIDDEN,
        )
    set_current_organization(organization)
    role = _get_current_role(request)
    if role not in ('supervisor', 'admin', 'super_admin'):
        return None, Response(
            {'detail': 'Accès réservé aux superviseurs et admins.'},
            status=status.HTTP_403_FORBIDDEN,
        )
    return organization, None


class CashClosingListView(APIView):
    permission_classes = [IsVendorOrCashierOrSupervisor]

    def get(self, request):
        organization, error_response = _require_supervisor(request)
        if error_response is not None:
            return error_response
        queryset = (
            CashClosing.objects
            .filter(organization=organization)
            .prefetch_related('items')
            .order_by('-created_at')
        )
        paginator = _Pagination()
        page = paginator.paginate_queryset(queryset, request)
        serializer = CashClosingSerializer(page, many=True)
        return paginator.get_paginated_response(serializer.data)

    def post(self, request):
        organization, error_response = _require_supervisor(request)
        if error_response is not None:
            return error_response
        serializer = CashClosingCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        validated = serializer.validated_data
        with transaction.atomic():
            closing = CashClosing.objects.create(
                organization=organization,
                closing_date=validated['closing_date'],
                balance_expected=validated.get('balance_expected', 0),
                comment=validated.get('comment', ''),
                initiator=request.user if request.user.is_authenticated else None,
            )
            items_payload = [
                CashClosingItem(
                    cash_closing=closing,
                    denomination=item['denomination'],
                    count=item['count'],
                )
                for item in validated['items']
            ]
            for entry in items_payload:
                entry.total_amount = entry.denomination * entry.count
            CashClosingItem.objects.bulk_create(items_payload)
            closing.refresh_from_db()
        response_serializer = CashClosingSerializer(closing)
        return Response(response_serializer.data, status=status.HTTP_201_CREATED)


class CashClosingDetailView(APIView):
    permission_classes = [IsVendorOrCashierOrSupervisor]

    def get(self, request, pk):
        organization, error_response = _require_supervisor(request)
        if error_response is not None:
            return error_response
        closing = CashClosing.objects.filter(
            pk=pk,
            organization=organization,
        ).prefetch_related('items').first()
        if closing is None:
            return Response(
                {'detail': 'Fermeture de caisse introuvable.'},
                status=status.HTTP_404_NOT_FOUND,
            )
        serializer = CashClosingSerializer(closing)
        return Response(serializer.data)


class CashClosingExpectedBalanceView(APIView):
    permission_classes = [IsVendorOrCashierOrSupervisor]

    def get(self, request):
        organization, error_response = _require_supervisor(request)
        if error_response is not None:
            return error_response
        date_param = request.query_params.get('date')
        if date_param:
            try:
                target_date = datetime.strptime(date_param, '%Y-%m-%d').date()
            except ValueError:
                return Response(
                    {'detail': 'Format de date invalide. Utilisez YYYY-MM-DD.'},
                    status=status.HTTP_400_BAD_REQUEST,
                )
        else:
            target_date = timezone.localdate()

        total_recharges = self._recharges_total(organization, target_date)
        return Response({
            'date': target_date.isoformat(),
            'total_recharges': total_recharges,
            'total': total_recharges,
        })

    def _recharges_total(self, organization, target_date):
        aggregate = CardRecharge.objects.filter(
            card_account__organization=organization,
            status='completed',
            created_at__date=target_date,
        ).aggregate(total=Sum('amount'))
        total = aggregate.get('total') or 0
        return int(total)
