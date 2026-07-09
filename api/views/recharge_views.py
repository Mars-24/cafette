import logging
import unicodedata
import uuid
from typing import Any, Dict, Optional

from datetime import datetime, time, timedelta
from django.db import transaction
from django.db.models import Q
from django.shortcuts import get_object_or_404
from rest_framework.views import APIView
from rest_framework.request import Request

from rest_framework.pagination import PageNumberPagination
from rest_framework.response import Response
from rest_framework import status as http_status

from django.utils import timezone

from api.permissions import IsVendorOrCashierOrSupervisor, _get_current_organization, _get_current_role
from api.serializers.card_ import (
    CardRechargeListSerializer,
    StaffMobilePaymentSerializer,
)
from cafette.context import set_current_organization
from cafette.utils.text_normalization import normalize_search_text
from cards.models import CardAccount, CardRecharge, CardTransaction, RechargeReference
from cards.views import create_cashpay_recharge_for_api

from organizations.models import ParentProfile

logger = logging.getLogger('cafette.rechargeur')


def _get_user_display(user):
    from api.user_display import get_user_display_name

    name = get_user_display_name(user)
    if name != 'Utilisateur':
        return name
    return str(user)


def _ensure_cash_reference(recharge: CardRecharge) -> str:
    """Retourne la référence non vide pour une recharge cash."""
    if recharge.reference:
        return recharge.reference

    generated = f"CASH-{recharge.id}"
    recharge.reference = generated
    recharge.save(update_fields=['reference'])
    return generated


def _get_card_ids_for_user(user_uuid, organization):
    card_ids = list(
        CardAccount.objects.filter(
            organization=organization,
            user_id=user_uuid,
        ).values_list('id', flat=True)
    )
    parent_profile = ParentProfile.objects.filter(
        organization=organization,
        user_id=user_uuid,
    ).prefetch_related('card_accounts').first()
    if parent_profile:
        parent_card_ids = parent_profile.card_accounts.filter(
            organization=organization,
        ).values_list('id', flat=True)
        card_ids.extend(parent_card_ids)
    # supprimer les doublons en conservant l'ordre
    return list(dict.fromkeys(card_ids))


class StandardResultsSetPagination(PageNumberPagination):
    page_size = 20
    page_size_query_param = 'page_size'
    max_page_size = 100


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


def _normalize_card_number(value):
    if not value:
        return None
    sanitized = value.replace('-', '').strip().upper()
    return sanitized or None


class CardRechargeListView(APIView):
    """Liste des recharges effectuées par le rechargeur (created_by=request.user)."""
    permission_classes = [IsVendorOrCashierOrSupervisor]
    pagination_class = StandardResultsSetPagination

    def get(self, request: Request):
        org = _get_current_organization(request)
        if not org:
            return Response(
                {'detail': 'No current organization.'},
                status=http_status.HTTP_403_FORBIDDEN,
            )
        set_current_organization(org)
        role = _get_current_role(request)
        user_id_param = (request.query_params.get('user_id') or '').strip()
        card_number_param = _normalize_card_number(
            request.query_params.get('card_account_number')
        )
        if card_number_param:
            qs = (
                CardRecharge.objects
                .filter(
                    card_account__organization=org,
                    card_account__card_number__iexact=card_number_param,
                )
                .select_related('card_account')
                .order_by('-created_at')
            )
        elif user_id_param:
            try:
                user_uuid = uuid.UUID(user_id_param)
            except ValueError:
                return Response(
                    {'detail': 'user_id must be a valid UUID.'},
                    status=http_status.HTTP_400_BAD_REQUEST,
                )
            card_ids = _get_card_ids_for_user(user_uuid, org)
            if not card_ids:
                return Response(
                    {'detail': "Aucune carte associée à cet utilisateur."},
                    status=http_status.HTTP_404_NOT_FOUND,
                )
            qs = (
                CardRecharge.objects
                .filter(card_account__organization=org, card_account_id__in=card_ids)
                .select_related('card_account')
                .order_by('-created_at')
            )
        elif role in ('supervisor', 'admin', 'super_admin'):
            qs = (
                CardRecharge.objects
                .filter(card_account__organization=org)
                .select_related('card_account')
                .order_by('-created_at')
            )
        else:
            qs = (
                CardRecharge.objects
                .filter(created_by=request.user)
                .select_related('card_account')
                .order_by('-created_at')
            )

        status_param = (request.query_params.get('status') or '').strip()
        if status_param == 'canceled':
            status_param = 'cancelled'
        if status_param:
            allowed_status = {choice[0] for choice in CardRecharge.STATUS_CHOICES}
            if status_param not in allowed_status:
                return Response(
                    {'detail': 'status must be one of: ' + ', '.join(sorted(allowed_status))},
                    status=http_status.HTTP_400_BAD_REQUEST,
                )
            qs = qs.filter(status=status_param)
        else:
            # Par défaut, afficher toutes les recharges visibles (complétées + annulées)
            qs = qs.filter(status__in=['completed', 'cancelled', 'canceled'])

        payment_method = (request.query_params.get('payment_method') or '').strip()
        if payment_method:
            allowed_methods = {choice[0] for choice in CardRecharge.PaymentMethod.choices}
            if payment_method not in allowed_methods:
                return Response(
                    {
                        'detail': 'payment_method must be one of: '
                        + ', '.join(sorted(allowed_methods))
                    },
                    status=http_status.HTTP_400_BAD_REQUEST,
                )
            qs = qs.filter(payment_method=payment_method)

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
            return Response({'detail': str(exc)}, status=http_status.HTTP_400_BAD_REQUEST)

        search = (request.query_params.get('search') or '').strip()
        if search:
            normalized_search = normalize_search_text(search)
            initial_results = qs.filter(
                Q(card_account__holder_first_name__icontains=search)
                | Q(card_account__holder_last_name__icontains=search)
                | Q(card_account__card_number__icontains=search)
                | Q(reference__icontains=search)
            )

            # Si la recherche normalisée est différente, chercher avec normalisation
            if normalized_search != search.lower():
                all_recharges = qs.all()
                normalized_ids = [
                    recharge.id for recharge in all_recharges
                    if (recharge.card_account and (
                        (normalized_search in normalize_search_text(recharge.card_account.holder_first_name or '')) or
                        (normalized_search in normalize_search_text(recharge.card_account.holder_last_name or '')) or
                        (normalized_search in normalize_search_text(recharge.card_account.card_number or ''))
                    )) or (normalized_search in normalize_search_text(recharge.reference or ''))
                ]
                qs = qs.filter(Q(id__in=initial_results) | Q(id__in=normalized_ids)).distinct()
            else:
                qs = initial_results
        min_amount_raw = request.query_params.get('min_amount')
        max_amount_raw = request.query_params.get('max_amount')

        def _parse_amount(raw_value, label):
            if raw_value in (None, ''):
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
            return Response({'detail': str(exc)}, status=http_status.HTTP_400_BAD_REQUEST)

        if min_amount is not None and max_amount is not None and min_amount > max_amount:
            return Response(
                {'detail': 'min_amount must be <= max_amount.'},
                status=http_status.HTTP_400_BAD_REQUEST,
            )

        if min_amount is not None:
            qs = qs.filter(amount__gte=min_amount)
        if max_amount is not None:
            qs = qs.filter(amount__lte=max_amount)

        paginator = self.pagination_class()
        page = paginator.paginate_queryset(qs, request)
        serializer = CardRechargeListSerializer(page, many=True)
        response = paginator.get_paginated_response(serializer.data)
        response.data['filtered_date'] = summary_date or ''
        return response



class CardRechargeCreateView(APIView):
    """Créer une recharge (espèces) pour un client scanné."""
    permission_classes = [IsVendorOrCashierOrSupervisor]

    def post(self, request):
        org = _get_current_organization(request)
        if not org:
            return Response({'detail': 'No current organization.'}, status=http_status.HTTP_403_FORBIDDEN)
        set_current_organization(org)

        card_account_id = request.data.get('card_account_id')
        amount = request.data.get('amount')

        if not card_account_id or not amount:
            return Response({'detail': 'card_account_id and amount are required.'}, status=http_status.HTTP_400_BAD_REQUEST)

        try:
            amount = int(amount)
        except (ValueError, TypeError):
            return Response({'detail': 'amount must be a positive integer.'}, status=http_status.HTTP_400_BAD_REQUEST)

        if amount <= 0:
            return Response({'detail': 'amount must be > 0.'}, status=http_status.HTTP_400_BAD_REQUEST)

        card_account = get_object_or_404(CardAccount, pk=card_account_id, is_active=True)

        try:
            with transaction.atomic():
                # Create recharge
                recharge = CardRecharge.objects.create(
                    card_account=card_account,
                    amount=amount,
                    payment_method=CardRecharge.PaymentMethod.CASH,
                    created_by=request.user,
                )
                # Ensure CardTransaction
                txn = create_or_update_card_transaction(recharge)

                # Update card balance
                card_account.balance = (card_account.balance or 0) + recharge.amount
                card_account.save(update_fields=['balance'])

            card_account.refresh_from_db()
            logger.info('[RechargeCreate] user=%s card=%s amount=%s new_balance=%s', request.user, card_account.card_number, amount, card_account.balance)

            return Response({
                'success': True,
                'recharge_id': str(recharge.id),
                'amount': amount,
                'new_balance': int(card_account.balance),
                'holder_name': f'{card_account.holder_first_name} {card_account.holder_last_name}'.strip(),
            }, status=http_status.HTTP_201_CREATED)

        except Exception as e:
            logger.error('[RechargeCreate] FAIL: %s', e)
            return Response({'detail': str(e)}, status=http_status.HTTP_400_BAD_REQUEST)


class CardRechargeUpdateView(APIView):
    """Modifier une recharge existante (superviseur/admin)."""
    permission_classes = [IsVendorOrCashierOrSupervisor]

    def patch(self, request, recharge_id):
        role = _get_current_role(request)
        if request.user.is_superuser or request.user.is_platform_admin:
            role = 'admin'
        if role not in ('supervisor', 'admin', 'super_admin'):
            return Response({'detail': 'Seul un superviseur ou admin peut modifier une recharge.'}, status=http_status.HTTP_403_FORBIDDEN)

        org = _get_current_organization(request)
        if not org:
            return Response({'detail': 'Aucune organisation assignée.'}, status=http_status.HTTP_403_FORBIDDEN)
        set_current_organization(org)

        new_amount = request.data.get('amount')
        if new_amount is None:
            return Response({'detail': 'amount requis.'}, status=http_status.HTTP_400_BAD_REQUEST)

        try:
            new_amount = int(new_amount)
        except (TypeError, ValueError):
            return Response({'detail': 'amount doit être un entier positif.'}, status=http_status.HTTP_400_BAD_REQUEST)

        if new_amount <= 0:
            return Response({'detail': 'amount doit être > 0.'}, status=http_status.HTTP_400_BAD_REQUEST)

        recharge = get_object_or_404(CardRecharge, id=recharge_id, card_account__organization=org)
        card = recharge.card_account

        try:
            with transaction.atomic():
                old_amount = int(recharge.amount)
                previous_balance = card.balance

                # Calculate new balance and validate it won't go negative
                delta = new_amount - old_amount
                new_balance = previous_balance + delta
                
                # IMPORTANT: Prevent negative balance
                if new_balance < 0:
                    return Response({
                        'detail': f'Impossible de modifier la recharge : le solde deviendrait négatif ({new_balance} FCFA). Solde actuel: {previous_balance} FCFA, Ancien montant: {old_amount} FCFA, Nouveau montant: {new_amount} FCFA.',
                        'current_balance': previous_balance,
                        'old_amount': old_amount,
                        'new_amount': new_amount,
                        'resulting_balance': new_balance
                    }, status=http_status.HTTP_400_BAD_REQUEST)

                # Préserver le montant d'origine lors de la première modification
                if recharge.original_amount is None:
                    recharge.original_amount = old_amount

                # Update recharge
                recharge.amount = new_amount
                recharge.updated_by = request.user
                recharge.save(update_fields=['amount', 'original_amount', 'updated_by', 'updated_at'])

                # Update/create corresponding CardTransaction
                txn = create_or_update_card_transaction(recharge)

                # Update balance by delta (safe now)
                card.balance = new_balance
                card.save(update_fields=['balance'])

            logger.info('[RechargeUpdate] recharge=%s old=%s new=%s balance=%s', recharge.id, old_amount, new_amount, card.balance)

            return Response({
                'success': True,
                'recharge_id': str(recharge.id),
                'original_amount': recharge.original_amount,
                'old_amount': old_amount,
                'new_amount': new_amount,
                'amount_delta': new_amount - old_amount,
                'previous_balance': int(previous_balance),
                'new_balance': int(card.balance),
                'payment_method': getattr(recharge, 'payment_method', None),
                'status': getattr(recharge, 'status', None),
                'holder_name': f'{card.holder_first_name} {card.holder_last_name}'.strip(),
                'card_account_id': str(card.id),
                'organization_id': str(org.id),
                'updated_by': _get_user_display(request.user),
                'updated_at': recharge.updated_at.isoformat() if recharge.updated_at else None,
            })

        except Exception as exc:
            logger.error('[RechargeUpdate] FAIL: %s', exc)
            return Response({'detail': str(exc)}, status=http_status.HTTP_400_BAD_REQUEST)


class CardRechargeStatusView(APIView):
    """Consulter le statut d'une recharge mobile pour une organisation."""
    permission_classes = [IsVendorOrCashierOrSupervisor]

    def get(self, request: Request, identifier: str) -> Response:
        org = _get_current_organization(request)
        if not org:
            return Response({'detail': 'Aucune organisation assignée.'}, status=http_status.HTTP_403_FORBIDDEN)
        set_current_organization(org)
        recharge: Optional[CardRecharge] = self._find_recharge(identifier, org.id)
        if not recharge:
            return Response({'detail': 'Référence invalide.'}, status=http_status.HTTP_404_NOT_FOUND)
        return Response(self._format_status_payload(recharge))

    @staticmethod
    def _find_recharge(identifier: str, organization_id) -> Optional[CardRecharge]:
        reference_qs = RechargeReference.objects.select_related('card_recharge__card_account')
        reference_match = reference_qs.filter(
            reference=identifier,
            card_recharge__card_account__organization_id=organization_id,
        ).first()
        if reference_match:
            return reference_match.card_recharge
        recharge_qs = CardRecharge.objects.select_related('card_account')
        return recharge_qs.filter(reference=identifier, card_account__organization_id=organization_id).first()

    @staticmethod
    def _format_status_payload(recharge: CardRecharge) -> Dict[str, Any]:
        status_messages: Dict[str, str] = {
            'pending': f"Paiement en attente pour {recharge.payment_operator or 'Inconnu'} {recharge.amount}",
            'completed': 'Paiement complété avec succès.',
            'failed': 'Paiement échoué.',
            'cancelled': 'Paiement annulé.',
        }
        message: str = status_messages.get(recharge.status, f"Statut actuel: {recharge.status}")
        return {
            'status': recharge.status,
            'message': message,
            'amount': recharge.amount,
            'reference': recharge.reference,
            'payment_operator': recharge.payment_operator,
            'payment_phone_number': recharge.payment_phone_number,
        }


class CardRechargeMobilePaymentView(APIView):
    """Initier une recharge mobile via l'API SEMOA pour le staff."""
    permission_classes = [IsVendorOrCashierOrSupervisor]

    def post(self, request: Request) -> Response:
        serializer: StaffMobilePaymentSerializer = StaffMobilePaymentSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(serializer.errors, status=http_status.HTTP_400_BAD_REQUEST)
        org = _get_current_organization(request)
        if not org:
            return Response({'detail': 'Aucune organisation assignée.'}, status=http_status.HTTP_403_FORBIDDEN)
        set_current_organization(org)
        card_account = self._get_card_account(serializer.validated_data['card_account_id'], org.id)
        if not card_account:
            return Response({'detail': 'Carte introuvable dans cette organisation.'}, status=http_status.HTTP_404_NOT_FOUND)
        try:
            result: Dict[str, Any] = create_cashpay_recharge_for_api(
                card_account=card_account,
                amount=serializer.validated_data['amount'],
                network=serializer.validated_data['network'],
                phone=serializer.validated_data['phone'],
                created_by=request.user,
            )
        except ValueError as exc:
            logger.error('[RechargeMobilePayment] FAIL user=%s card=%s error=%s', request.user, card_account.id, exc)
            return Response({'detail': str(exc)}, status=http_status.HTTP_400_BAD_REQUEST)
        logger.info(
            '[RechargeMobilePayment] user=%s card=%s amount=%s identifier=%s',
            request.user,
            card_account.card_number,
            serializer.validated_data['amount'],
            result.get('identifier'),
        )
        return Response(result, status=http_status.HTTP_201_CREATED)

    @staticmethod
    def _get_card_account(card_account_id: uuid.UUID, organization_id) -> Optional[CardAccount]:
        try:
            return CardAccount.objects.get(pk=card_account_id, organization_id=organization_id, is_active=True)
        except CardAccount.DoesNotExist:
            return None


def create_or_update_card_transaction(recharge: CardRecharge) -> CardTransaction:
    """
    Ensures a CardTransaction exists for a recharge and matches its amount.
    Returns the transaction object.
    Must be called inside a transaction.atomic block.
    """
    # Determine reference
    reference_value = _ensure_cash_reference(recharge)

    txn, created = CardTransaction.objects.get_or_create(
        reference=reference_value,
        card_account=recharge.card_account,
        transaction_type=CardTransaction.TransactionType.CREDIT,
        defaults={
            "amount": recharge.amount,
            "description": f"Cash recharge #{recharge.id} for card {recharge.card_account.card_number}",
        }
    )

    if not created and txn.amount != recharge.amount:
        txn.amount = recharge.amount
        txn.save(update_fields=['amount', 'updated_at'])

    return txn


class CardSearchView(APIView):
    """Rechercher des cartes par numéro partiel pour la recharge (autocomplétion)."""
    permission_classes = [IsVendorOrCashierOrSupervisor]

    def get(self, request):
        org = _get_current_organization(request)
        if not org:
            return Response(
                {'detail': 'Aucune organisation assignée.'},
                status=http_status.HTTP_403_FORBIDDEN
            )
        set_current_organization(org)

        card_number = (request.query_params.get('card_number') or '').strip()
        if not card_number:
            # Retourner une liste vide si aucun terme de recherche
            return Response({'results': [], 'count': 0})

        # Normalize search term (remove dashes, spaces, accents, lowercase)
        # Ex: "Dègue-123" -> "degue123"
        normalized_search = normalize_search_text(card_number.replace('-', '').replace(' ', ''))

        # Chercher toutes les cartes qui contiennent le terme (pas juste égalité exacte)
        all_cards = CardAccount.objects.filter(organization=org, is_active=True).order_by('card_number')
        matching_cards = []

        for card in all_cards:
            # Normaliser le numéro de carte
            card_normalized = normalize_search_text(card.card_number.replace('-', '').replace(' ', ''))

            # Vérifier si le terme de recherche est contenu dans le numéro de carte
            if normalized_search in card_normalized:
                first = getattr(card, 'holder_first_name', '') or ''
                last = getattr(card, 'holder_last_name', '') or ''
                holder_name = f'{first} {last}'.strip() if first or last else None

                matching_cards.append({
                    'id': str(card.id),
                    'card_number': card.card_number,
                    'holder_name': holder_name,
                    'holder_first_name': first,
                    'holder_last_name': last,
                    'balance': int(card.balance or 0),
                    'user_id': str(card.user_id) if card.user_id else None,
                })

            # Limiter à 20 résultats pour la performance
            if len(matching_cards) >= 20:
                break

        return Response({
            'results': matching_cards,
            'count': len(matching_cards),
        })


class CardRechargeCancelView(APIView):
    """Annuler une recharge existante (superviseur/admin)."""
    permission_classes = [IsVendorOrCashierOrSupervisor]

    def post(self, request, recharge_id):
        role = _get_current_role(request)
        if request.user.is_superuser or request.user.is_platform_admin:
            role = 'admin'
        if role not in ('supervisor', 'admin', 'super_admin'):
            return Response(
                {'detail': 'Seul un superviseur ou admin peut annuler une recharge.'},
                status=http_status.HTTP_403_FORBIDDEN
            )
        org = _get_current_organization(request)
        if not org:
            return Response(
                {'detail': 'Aucune organisation assignée.'},
                status=http_status.HTTP_403_FORBIDDEN
            )
        set_current_organization(org)

        recharge = get_object_or_404(CardRecharge, id=recharge_id, card_account__organization=org)
        card = recharge.card_account

        # Check if already canceled
        if hasattr(recharge, 'status') and recharge.status in ('cancelled', 'canceled'):
            return Response(
                {'detail': 'Cette recharge a déjà été annulée.'},
                status=http_status.HTTP_400_BAD_REQUEST
            )

        try:
            with transaction.atomic():
                recharge_amount = int(recharge.amount)
                current_balance = card.balance
                previous_balance = current_balance
                
                # Autoriser les soldes négatifs jusqu'à -3000 (comme pour les ventes)
                new_balance = current_balance - recharge_amount
                
                if new_balance < -3000:
                    return Response({
                        'detail': f'Impossible d\'annuler cette recharge : le solde deviendrait inférieur à -3000 FCFA ({new_balance} FCFA). Solde actuel: {current_balance} FCFA, Montant recharge: {recharge_amount} FCFA.',
                        'current_balance': int(current_balance),
                        'recharge_amount': recharge_amount,
                        'resulting_balance': new_balance
                    }, status=http_status.HTTP_400_BAD_REQUEST)
                
                # Utiliser le montant complet de la recharge (autorise les soldes négatifs)
                refundable_amount = recharge_amount

                # Mark recharge as canceled if the field exists
                if hasattr(recharge, 'status'):
                    logger.info(f'[RechargeCancel] AVANT: status={recharge.status}')
                    CardRecharge.objects.filter(pk=recharge.pk).update(status='cancelled')
                    recharge.refresh_from_db()
                    logger.info(f'[RechargeCancel] APRÈS: status={recharge.status}')
                    logger.info(f'[RechargeCancel] VÉRIFICATION: status={recharge.status}')

                # Ajouter les informations d'annulation dans les notes
                user_name = _get_user_display(request.user)
                canceled_note = f"[ANNULÉE le {timezone.now().strftime('%Y-%m-%d %H:%M')} par {user_name}]"
                if recharge.notes:
                    recharge.notes = f"{canceled_note}\n{recharge.notes}"
                else:
                    recharge.notes = canceled_note
                recharge.save(update_fields=['notes'])

                # Create a cancellation transaction (DEBIT)
                # Le signal update_balance_on_save mettra automatiquement à jour le solde
                cancel_reference = f"CANCEL-{recharge.id}"
                CardTransaction.objects.create(
                    reference=cancel_reference,
                    card_account=card,
                    transaction_type=CardTransaction.TransactionType.DEBIT,
                    amount=refundable_amount,
                    description=f"Annulation recharge #{recharge.id} - {card.card_number} (montant: {refundable_amount} FCFA)",
                )

                # Recharger la carte pour obtenir le solde mis à jour par le signal
                card.refresh_from_db()
                
                # Détails du remboursement pour la réponse
                is_negative_balance = card.balance < 0
                response_message = (
                    f"Recharge annulée. "
                    f"Solde actuel: {card.balance} FCFA."
                )

            logger.info(
                '[RechargeCancel] recharge=%s recharge_amount=%s refundable_amount=%s old_balance=%s new_balance=%s canceled_by=%s',
                recharge.id,
                recharge_amount,
                refundable_amount,
                previous_balance,
                card.balance,
                request.user
            )

            return Response({
                'success': True,
                'recharge_id': str(recharge.id),
                'recharge_amount': recharge_amount,
                'refunded_amount': refundable_amount,
                'recharge_status': getattr(recharge, 'status', None),
                'new_balance': int(card.balance),
                'is_negative_balance': is_negative_balance,
                'message': response_message,
                'holder_name': f'{card.holder_first_name} {card.holder_last_name}'.strip(),
                'canceled_by': _get_user_display(request.user),
                'canceled_at': timezone.now().isoformat(),
            }, status=http_status.HTTP_200_OK)

        except Exception as exc:
            logger.error('[RechargeCancel] FAIL: %s', exc)
            return Response({'detail': str(exc)}, status=http_status.HTTP_400_BAD_REQUEST)