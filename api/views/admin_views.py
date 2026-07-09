"""Vues CRUD admin pour les 8 modules de gestion utilisateurs."""
from datetime import datetime, timedelta
import os
import secrets
from typing import List, Tuple
from uuid import UUID

from django.conf import settings
from django.db.models import Sum, Count, Avg, Max, Q
from django.db.models.functions import TruncDate
from django.utils import timezone
from django.db import IntegrityError
from django.http import FileResponse
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework.pagination import PageNumberPagination


from api.permissions import (
    IsAdminOfOrganization,
    IsAdminOrSupervisorOfOrganization,
    _get_current_organization,
)
from api.serializers.admin_ import (
    FamilyListSerializer, FamilyDetailSerializer,
    ParentProfileListSerializer, ParentProfileDetailSerializer,
    StudentProfileListSerializer, StudentProfileDetailSerializer,
    ClassroomListSerializer, ClassroomDetailSerializer,
    EmployeeProfileListSerializer, EmployeeProfileDetailSerializer,
    CardAccountAdminListSerializer, CardAccountAdminDetailSerializer,
    StaffMemberListSerializer, StaffMemberDetailSerializer,
)
from cafette.context import set_current_organization
from cafette.utils.text_normalization import normalize_search_text
from cards.models import CardAccount, CardRecharge, CardTransaction, CardPurchase
from organizations.models import (
    Family, ParentProfile, StudentProfile, Classroom, EmployeeProfile, Organization,
)
from django.contrib.auth import get_user_model
from staff.models import StaffProfile
from stores.models import Sale, SaleItem
from stores.sale_status import active_sales_q
from accounts.models import UserOrganizationRole
from cards.shell import ensure_card_file


class AdminPagination(PageNumberPagination):
    page_size = 20
    page_size_query_param = 'page_size'
    max_page_size = 100


def _org_or_404(request):
    """Retourne l'organisation courante ou une Response 404."""
    org = _get_current_organization(request)
    if org:
        set_current_organization(org)
    return org


kRechargeRoles: Tuple[str, ...] = (
    UserOrganizationRole.Role.CASHIER,
    UserOrganizationRole.Role.SUPERVISOR,
    UserOrganizationRole.Role.ADMIN,
)


def _recharge_user_ids(org: Organization) -> List[UUID]:
    """Retourne les identifiants utilisateurs autorisés à recharger pour une organisation."""
    return list(
        UserOrganizationRole.objects
        .filter(organization=org, role__in=kRechargeRoles)
        .values_list('user_id', flat=True)
    )


kSaleRoles: Tuple[str, ...] = (
    UserOrganizationRole.Role.VENDOR,
    UserOrganizationRole.Role.SUPERVISOR,
    UserOrganizationRole.Role.ADMIN,
)


def _sale_user_ids(org: Organization) -> List[UUID]:
    """Retourne les identifiants utilisateurs autorisés à vendre pour une organisation."""
    return list(
        UserOrganizationRole.objects
        .filter(organization=org, role__in=kSaleRoles)
        .values_list('user_id', flat=True)
    )


def _ensure_staff_profiles_for_org_role(org: Organization, role: str) -> None:
    """Crée les StaffProfile manquants pour les utilisateurs ayant un rôle dans l'organisation."""
    user_ids = list(
        UserOrganizationRole.objects
        .filter(organization=org, role=role)
        .values_list('user_id', flat=True)
    )
    if not user_ids:
        return
    existing_user_ids = set(
        StaffProfile.objects
        .filter(user_id__in=user_ids)
        .values_list('user_id', flat=True)
    )
    missing_user_ids = [user_id for user_id in user_ids if user_id not in existing_user_ids]
    if not missing_user_ids:
        return
    user_model = get_user_model()
    users_by_id = {
        user.id: user
        for user in user_model.objects.filter(id__in=missing_user_ids)
    }
    for user_id in missing_user_ids:
        user = users_by_id.get(user_id)
        if not user:
            continue
        user_email = (getattr(user, 'email', None) or '').strip()
        if not user_email:
            continue
        try:
            staff_profile, _ = StaffProfile.objects.get_or_create(
                user=user,
                defaults={
                    'email': user_email,
                },
            )
            staff_profile.organizations.add(org)
            print(f"[DEBUG] StaffProfile created for user {user.id} ({user_email}) org {org.name}")
        except IntegrityError as e:
            print(f"[WARN] IntegrityError creating StaffProfile for user {user.id}: {e}")
            continue
        except Exception as e:
            print(f"[ERROR] Unexpected error creating StaffProfile for user {user.id}: {e}")
            raise


# ═══════════════════════════════════════════════════════════════════════════════
# Base class
# ═══════════════════════════════════════════════════════════════════════════════
class AdminListCreateView(APIView):
    """Base pour list + create."""
    permission_classes = [IsAdminOfOrganization]
    pagination_class = AdminPagination
    list_serializer_class = None
    detail_serializer_class = None

    def get_queryset(self, org):
        raise NotImplementedError

    def get(self, request):
        org = _org_or_404(request)
        if not org:
            return Response({'detail': 'Aucune organisation.'}, status=status.HTTP_404_NOT_FOUND)
        qs = self.get_queryset(org)
        search = request.query_params.get('search', '').strip()
        if search:
            qs = self.filter_search(qs, search)
        print(f"[DEBUG] {self.__class__.__name__} queryset count: {qs.count()}")
        try:
            paginator = self.pagination_class()
            page = paginator.paginate_queryset(qs, request)
            if page is None:
                serializer = self.list_serializer_class(qs, many=True)
                return Response(serializer.data)
            serializer = self.list_serializer_class(page, many=True)
            return paginator.get_paginated_response(serializer.data)
        except Exception as e:
            print(f"[ERROR] {self.__class__.__name__} serialization/pagination error: {e}")
            raise

    def post(self, request):
        org = _org_or_404(request)
        if not org:
            return Response({'detail': 'Aucune organisation.'}, status=status.HTTP_404_NOT_FOUND)
        serializer = self.detail_serializer_class(data=request.data)
        serializer.is_valid(raise_exception=True)
        self.perform_create(serializer, org)
        return Response(serializer.data, status=status.HTTP_201_CREATED)

    def perform_create(self, serializer, org):
        serializer.save(organization=org)

    def filter_search(self, qs, search):
        return qs


class AdminDetailView(APIView):
    """Base pour retrieve + update + delete."""
    permission_classes = [IsAdminOfOrganization]
    detail_serializer_class = None
    model = None

    def get_object(self, org, pk):
        raise NotImplementedError

    def get(self, request, pk):
        org = _org_or_404(request)
        if not org:
            return Response({'detail': 'Aucune organisation.'}, status=status.HTTP_404_NOT_FOUND)
        obj = self.get_object(org, pk)
        if not obj:
            return Response({'detail': 'Non trouvé.'}, status=status.HTTP_404_NOT_FOUND)
        serializer = self.detail_serializer_class(obj)
        return Response(serializer.data)

    def put(self, request, pk):
        org = _org_or_404(request)
        if not org:
            return Response({'detail': 'Aucune organisation.'}, status=status.HTTP_404_NOT_FOUND)
        obj = self.get_object(org, pk)
        if not obj:
            return Response({'detail': 'Non trouvé.'}, status=status.HTTP_404_NOT_FOUND)
        serializer = self.detail_serializer_class(obj, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data)

    def delete(self, request, pk):
        org = _org_or_404(request)
        if not org:
            return Response({'detail': 'Aucune organisation.'}, status=status.HTTP_404_NOT_FOUND)
        obj = self.get_object(org, pk)
        if not obj:
            return Response({'detail': 'Non trouvé.'}, status=status.HTTP_404_NOT_FOUND)
        obj.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


# ═══════════════════════════════════════════════════════════════════════════════
# Familles
# ═══════════════════════════════════════════════════════════════════════════════
class FamilyListCreateView(AdminListCreateView):
    list_serializer_class = FamilyListSerializer
    detail_serializer_class = FamilyDetailSerializer

    def get_queryset(self, org):
        return Family.objects.filter(organization=org).order_by('-created_at')

    def filter_search(self, qs, search):
        normalized_search = normalize_search_text(search)
        initial_results = qs.filter(name__icontains=search)

        if normalized_search != search.lower():
            all_items = qs.all()
            normalized_ids = [
                item.id for item in all_items
                if normalized_search in normalize_search_text(item.name or '')
            ]
            return qs.filter(Q(id__in=initial_results) | Q(id__in=normalized_ids)).distinct()

        return initial_results


class FamilyDetailView(AdminDetailView):
    detail_serializer_class = FamilyDetailSerializer

    def get_object(self, org, pk):
        return Family.objects.filter(organization=org, pk=pk).first()


# ═══════════════════════════════════════════════════════════════════════════════
# Parents
# ═══════════════════════════════════════════════════════════════════════════════
class ParentListCreateView(AdminListCreateView):
    list_serializer_class = ParentProfileListSerializer
    detail_serializer_class = ParentProfileDetailSerializer

    def get_queryset(self, org):
        return (
            ParentProfile.objects
            .filter(card_accounts__organization=org)
            .select_related('user')
            .distinct()
            .order_by('-created_at')
        )

    def filter_search(self, qs, search):
        from django.db.models import Q
        normalized_search = normalize_search_text(search)
        initial_results = qs.filter(
            Q(user__first_name__icontains=search) |
            Q(user__last_name__icontains=search) |
            Q(user__email__icontains=search)
        )

        if normalized_search != search.lower():
            all_items = qs.all()
            normalized_ids = [
                item.id for item in all_items
                if (normalized_search in normalize_search_text(item.user.first_name or '')) or
                   (normalized_search in normalize_search_text(item.user.last_name or '')) or
                   (normalized_search in normalize_search_text(item.user.email or ''))
            ]
            return qs.filter(Q(id__in=initial_results) | Q(id__in=normalized_ids)).distinct()

        return initial_results


class ParentDetailView(AdminDetailView):
    detail_serializer_class = ParentProfileDetailSerializer

    def get_object(self, org, pk):
        return (
            ParentProfile.objects
            .filter(card_accounts__organization=org, pk=pk)
            .select_related('user')
            .first()
        )


# ═══════════════════════════════════════════════════════════════════════════════
# Étudiants
# ═══════════════════════════════════════════════════════════════════════════════
class StudentListCreateView(AdminListCreateView):
    list_serializer_class = StudentProfileListSerializer
    detail_serializer_class = StudentProfileDetailSerializer

    def get_queryset(self, org):
        return (
            StudentProfile.objects
            .filter(card_account__organization=org)  # Filtre par card_account comme les autres
            .select_related('card_account', 'classroom')
            .order_by('-created_at')
        )

    def filter_search(self, qs, search):
        from django.db.models import Q
        normalized_search = normalize_search_text(search)
        initial_results = qs.filter(
            Q(card_account__holder_first_name__icontains=search) |
            Q(card_account__holder_last_name__icontains=search) |
            Q(student_id__icontains=search)
        )

        if normalized_search != search.lower():
            all_items = qs.all()
            normalized_ids = [
                item.id for item in all_items
                if (item.card_account and (
                    (normalized_search in normalize_search_text(item.card_account.holder_first_name or '')) or
                    (normalized_search in normalize_search_text(item.card_account.holder_last_name or ''))
                )) or (normalized_search in normalize_search_text(item.student_id or ''))
            ]
            return qs.filter(Q(id__in=initial_results) | Q(id__in=normalized_ids)).distinct()

        return initial_results

    def perform_create(self, serializer, org):
        serializer.save()


class StudentDetailView(AdminDetailView):
    detail_serializer_class = StudentProfileDetailSerializer

    def get_object(self, org, pk):
        return (
            StudentProfile.objects
            .filter(card_account__organization=org, pk=pk)
            .select_related('card_account', 'classroom')
            .first()
        )


# ═══════════════════════════════════════════════════════════════════════════════
# Salles de classe
# ═══════════════════════════════════════════════════════════════════════════════
class ClassroomListCreateView(AdminListCreateView):
    list_serializer_class = ClassroomListSerializer
    detail_serializer_class = ClassroomDetailSerializer

    def get_queryset(self, org):
        return Classroom.objects.filter(organization=org).order_by('education_level', 'name')

    def filter_search(self, qs, search):
        normalized_search = normalize_search_text(search)
        initial_results = qs.filter(name__icontains=search)

        if normalized_search != search.lower():
            all_items = qs.all()
            normalized_ids = [
                item.id for item in all_items
                if normalized_search in normalize_search_text(item.name or '')
            ]
            return qs.filter(Q(id__in=initial_results) | Q(id__in=normalized_ids)).distinct()

        return initial_results


class ClassroomDetailView(AdminDetailView):
    detail_serializer_class = ClassroomDetailSerializer

    def get_object(self, org, pk):
        return Classroom.objects.filter(organization=org, pk=pk).first()


# ═══════════════════════════════════════════════════════════════════════════════
# Employés
# ═══════════════════════════════════════════════════════════════════════════════
class EmployeeListCreateView(AdminListCreateView):
    list_serializer_class = EmployeeProfileListSerializer
    detail_serializer_class = EmployeeProfileDetailSerializer

    def get_queryset(self, org):
        return (
            EmployeeProfile.objects
            .filter(card_account__organization=org)
            .select_related('card_account')
            .order_by('-created_at')
        )

    def filter_search(self, qs, search):
        from django.db.models import Q
        normalized_search = normalize_search_text(search)
        initial_results = qs.filter(
            Q(card_account__holder_first_name__icontains=search) |
            Q(card_account__holder_last_name__icontains=search) |
            Q(employee_id__icontains=search)
        )

        if normalized_search != search.lower():
            all_items = qs.all()
            normalized_ids = [
                item.id for item in all_items
                if (item.card_account and (
                    (normalized_search in normalize_search_text(item.card_account.holder_first_name or '')) or
                    (normalized_search in normalize_search_text(item.card_account.holder_last_name or ''))
                )) or (normalized_search in normalize_search_text(item.employee_id or ''))
            ]
            return qs.filter(Q(id__in=initial_results) | Q(id__in=normalized_ids)).distinct()

        return initial_results

    def perform_create(self, serializer, org):
        serializer.save()


class EmployeeDetailView(AdminDetailView):
    detail_serializer_class = EmployeeProfileDetailSerializer

    def get_object(self, org, pk):
        return (
            EmployeeProfile.objects
            .filter(card_account__organization=org, pk=pk)
            .select_related('card_account')
            .first()
        )


# ═══════════════════════════════════════════════════════════════════════════════
# Cartes
# ═══════════════════════════════════════════════════════════════════════════════
class CardAccountAdminListView(AdminListCreateView):
    permission_classes = [IsAdminOrSupervisorOfOrganization]
    list_serializer_class = CardAccountAdminListSerializer
    detail_serializer_class = CardAccountAdminDetailSerializer

    def get_queryset(self, org):
        return (
            CardAccount.objects
            .filter(organization=org)
            .select_related('user')
            .prefetch_related('parents__user')
            .order_by('-created_at')
        )

    def filter_search(self, qs, search):
        # Normaliser le terme de recherche (retirer accents, minuscules)
        normalized_search = normalize_search_text(search)

        # Recherche en deux étapes pour supporter la recherche sans accents:
        # 1. Recherche classique case-insensitive
        # 2. Filtrage manuel pour les cas avec accents
        initial_results = qs.filter(
            Q(card_number__icontains=search) |
            Q(holder_first_name__icontains=search) |
            Q(holder_last_name__icontains=search) |
            Q(holder_phone_number__icontains=search)
        )

        # Si la recherche normalisée est différente, chercher aussi avec normalisation
        if normalized_search != search.lower():
            all_cards = qs.all()
            normalized_ids = [
                card.id for card in all_cards
                if (normalized_search in normalize_search_text(card.card_number or '')) or
                   (normalized_search in normalize_search_text(card.holder_first_name or '')) or
                   (normalized_search in normalize_search_text(card.holder_last_name or '')) or
                   (normalized_search in normalize_search_text(card.holder_phone_number or ''))
            ]
            # Combiner les résultats
            return qs.filter(Q(id__in=initial_results) | Q(id__in=normalized_ids)).distinct()

        return initial_results

    def get(self, request):
        org = _org_or_404(request)
        if not org:
            return Response({'detail': 'Aucune organisation.'}, status=status.HTTP_404_NOT_FOUND)
        qs = self.get_queryset(org)

        search = request.query_params.get('search', '').strip()
        if search:
            qs = self.filter_search(qs, search)

        status_filter = request.query_params.get('status', '').strip()
        if status_filter:
            qs = qs.filter(status=status_filter)

        holder_type = request.query_params.get('holder_type', '').strip()
        if holder_type:
            qs = qs.filter(holder_type=holder_type)

        overdrawn = request.query_params.get('overdrawn', '').strip()
        if overdrawn == 'true':
            qs = qs.filter(balance__lt=0)
        elif overdrawn == 'false':
            qs = qs.filter(balance__gte=0)

        try:
            paginator = self.pagination_class()
            page = paginator.paginate_queryset(qs, request)
            if page is None:
                serializer = self.list_serializer_class(qs, many=True)
                return Response(serializer.data)
            serializer = self.list_serializer_class(page, many=True)
            return paginator.get_paginated_response(serializer.data)
        except Exception as e:
            print(f"[ERROR] {self.__class__.__name__} serialization/pagination error: {e}")
            raise

    def post(self, request):
        return Response(
            {'detail': "Création de carte non supportée via l'API admin."},
            status=status.HTTP_405_METHOD_NOT_ALLOWED,
        )


class CardAccountAdminDetailView(AdminDetailView):
    permission_classes = [IsAdminOrSupervisorOfOrganization]
    detail_serializer_class = CardAccountAdminDetailSerializer
    model = CardAccount

    def get_object(self, org, pk):
        return (
            CardAccount.objects
            .filter(organization=org, pk=pk)
            .prefetch_related('parents__user')
            .first()
        )

    def put(self, request, pk):
        org = _org_or_404(request)
        if not org:
            return Response({'detail': 'Aucune organisation.'}, status=status.HTTP_404_NOT_FOUND)
        obj = self.get_object(org, pk)
        if not obj:
            return Response({'detail': 'Non trouvé.'}, status=status.HTTP_404_NOT_FOUND)
        
        # Vérifier si is_active est modifié
        new_is_active = request.data.get('is_active')
        if new_is_active is not None and new_is_active != obj.is_active:
            # Utiliser la logique dédiée pour l'activation/désactivation
            obj.is_active = new_is_active
            if new_is_active:
                obj.status = CardAccount.Status.ACTIVE
                obj.deactivated_at = None
                obj.deactivation_reason = ''
            else:
                obj.status = CardAccount.Status.DEACTIVATED
                obj.deactivated_at = timezone.now()
                deactivation_reason = (request.data.get('deactivation_reason') or '').strip()
                if deactivation_reason:
                    obj.deactivation_reason = deactivation_reason
            obj.save(update_fields=[
                'is_active', 'status', 'deactivated_at',
                'deactivation_reason', 'updated_at',
            ])
            serializer = self.detail_serializer_class(obj, context={'request': request})
            return Response(serializer.data)
        
        # Sinon, utiliser le serializer standard
        serializer = self.detail_serializer_class(obj, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data)


class CardAccountToggleActiveView(APIView):
    """Active ou désactive une carte (POST)."""
    permission_classes = [IsAdminOrSupervisorOfOrganization]

    def post(self, request, pk):
        org = _org_or_404(request)
        if not org:
            return Response(
                {'detail': 'Aucune organisation.'},
                status=status.HTTP_404_NOT_FOUND,
            )
        card = (
            CardAccount.objects
            .filter(pk=pk, organization=org)
            .select_related('organization')
            .prefetch_related('parents__user')
            .first()
        )
        if not card:
            return Response(
                {'detail': 'Carte introuvable.'},
                status=status.HTTP_404_NOT_FOUND,
            )

        new_is_active = not card.is_active
        card.is_active = new_is_active
        if new_is_active:
            card.status = CardAccount.Status.ACTIVE
            card.deactivated_at = None
            card.deactivation_reason = ''
        else:
            card.status = CardAccount.Status.DEACTIVATED
            card.deactivated_at = timezone.now()
            deactivation_reason = (request.data.get('reason') or '').strip()
            if deactivation_reason:
                card.deactivation_reason = deactivation_reason
        card.save(update_fields=[
            'is_active', 'status', 'deactivated_at',
            'deactivation_reason', 'updated_at',
        ])

        serializer = CardAccountAdminDetailSerializer(
            card,
            context={'request': request},
        )
        return Response(serializer.data)


class CardAccountStatsView(APIView):
    """Statistiques agrégées (recharges + ventes) pour une carte (GET)."""
    permission_classes = [IsAdminOrSupervisorOfOrganization]

    def get(self, request, pk):
        org = _org_or_404(request)
        if not org:
            return Response(
                {'detail': 'Aucune organisation.'},
                status=status.HTTP_404_NOT_FOUND,
            )
        now = timezone.now()
        period = (request.query_params.get('period') or 'today').strip().lower()
        start_date_str = (request.query_params.get('start_date') or '').strip()
        end_date_str = (request.query_params.get('end_date') or '').strip()
        today_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
        week_start = today_start - timedelta(days=today_start.weekday())
        month_start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        filter_start = None
        filter_end = None
        filtered_meta = {'type': period}

        def _parse_date(date_str, label, end_of_day=False):
            try:
                parsed = datetime.strptime(date_str, '%Y-%m-%d')
            except ValueError:
                raise ValueError(f"{label} invalide (YYYY-MM-DD).")
            if end_of_day:
                parsed = parsed.replace(hour=23, minute=59, second=59, microsecond=999999)
            else:
                parsed = parsed.replace(hour=0, minute=0, second=0, microsecond=0)
            return timezone.make_aware(parsed)

        try:
            if period in ('', 'today'):
                filter_start = today_start
                filter_end = today_start + timedelta(days=1)
                filtered_meta = {'type': 'today'}
            elif period == 'week':
                filter_start = week_start
                filter_end = week_start + timedelta(days=7)
                filtered_meta = {'type': 'week'}
            elif period == 'month':
                filter_start = month_start
                if month_start.month == 12:
                    filter_end = month_start.replace(year=month_start.year + 1, month=1)
                else:
                    filter_end = month_start.replace(month=month_start.month + 1)
                filtered_meta = {'type': 'month'}
            elif period == 'custom':
                if not start_date_str:
                    return Response(
                        {'detail': 'start_date est requis pour period=custom.'},
                        status=status.HTTP_400_BAD_REQUEST,
                    )
                filter_start = _parse_date(start_date_str, 'start_date')
                if end_date_str:
                    filter_end = _parse_date(end_date_str, 'end_date', end_of_day=True)
                else:
                    filter_end = filter_start + timedelta(days=1) - timedelta(microseconds=1)
                filtered_meta = {
                    'type': 'custom',
                    'start_date': start_date_str,
                    'end_date': end_date_str or start_date_str,
                }
            else:
                return Response(
                    {'detail': 'period doit être today, week, month ou custom.'},
                    status=status.HTTP_400_BAD_REQUEST,
                )
        except ValueError as exc:
            return Response({'detail': str(exc)}, status=status.HTTP_400_BAD_REQUEST)

        card = (
            CardAccount.objects
            .filter(pk=pk, organization=org)
            .select_related('organization')
            .first()
        )
        if not card:
            return Response(
                {'detail': 'Carte introuvable.'},
                status=status.HTTP_404_NOT_FOUND,
            )

        sales_qs = Sale.objects.filter(card_account=card).filter(active_sales_q())
        if filter_start:
            sales_qs = sales_qs.filter(created_at__gte=filter_start)
        if filter_end:
            sales_qs = sales_qs.filter(created_at__lt=filter_end)
        sales_agg = sales_qs.aggregate(count=Count('id'), total=Sum('total_amount'))

        recharges_qs = CardRecharge.objects.filter(card_account=card, status='completed')
        if filter_start:
            recharges_qs = recharges_qs.filter(created_at__gte=filter_start)
        if filter_end:
            recharges_qs = recharges_qs.filter(created_at__lt=filter_end)
        recharges_agg = recharges_qs.aggregate(count=Count('id'), total=Sum('amount'))

        return Response(
            {
                'card_id': str(card.id),
                'period': filtered_meta,
                'sales': {
                    'count': sales_agg.get('count') or 0,
                    'total_amount': float(sales_agg.get('total') or 0),
                },
                'recharges': {
                    'count': recharges_agg.get('count') or 0,
                    'total_amount': float(recharges_agg.get('total') or 0),
                },
            },
            status=status.HTTP_200_OK,
        )


class CardAccountRotateQrView(APIView):
    """Rotation du QR code d'une carte (POST)."""
    permission_classes = [IsAdminOrSupervisorOfOrganization]

    def post(self, request, pk):
        org = _org_or_404(request)
        if not org:
            return Response(
                {'detail': 'Aucune organisation.'},
                status=status.HTTP_404_NOT_FOUND,
            )
        card = (
            CardAccount.objects
            .filter(pk=pk, organization=org)
            .select_related('organization')
            .prefetch_related('parents__user')
            .first()
        )
        if not card:
            return Response(
                {'detail': 'Carte introuvable.'},
                status=status.HTTP_404_NOT_FOUND,
            )
        try:
            card.rotate_qr()
            card.status = CardAccount.Status.REPRINT
            card.save(update_fields=[
                'status',
                'updated_at',
            ])
        except Exception as exc:
            return Response(
                {'detail': f"Rotation du QR échouée: {str(exc)}"},
                status=status.HTTP_400_BAD_REQUEST,
            )
        serializer = CardAccountAdminDetailSerializer(
            card,
            context={'request': request},
        )
        return Response(
            {
                'detail': 'QR rotaté avec succès.',
                'card': serializer.data,
            },
            status=status.HTTP_200_OK,
        )


class CardAccountRegenerateFileView(APIView):
    """Régénère le fichier carte (PDF) d'une carte (POST)."""
    permission_classes = [IsAdminOrSupervisorOfOrganization]

    def post(self, request, pk):
        org = _org_or_404(request)
        if not org:
            return Response(
                {'detail': 'Aucune organisation.'},
                status=status.HTTP_404_NOT_FOUND,
            )
        card = (
            CardAccount.objects
            .filter(pk=pk, organization=org)
            .select_related('organization')
            .prefetch_related('parents__user')
            .first()
        )
        if not card:
            return Response(
                {'detail': 'Carte introuvable.'},
                status=status.HTTP_404_NOT_FOUND,
            )
        try:
            result = ensure_card_file(card, force_regenerate=True)
        except Exception as exc:
            return Response(
                {'detail': f"Régénération du fichier échouée: {str(exc)}"},
                status=status.HTTP_400_BAD_REQUEST,
            )
        serializer = CardAccountAdminDetailSerializer(
            card,
            context={'request': request},
        )
        return Response(
            {
                'detail': 'Fichier carte régénéré avec succès.',
                'result': result,
                'card': serializer.data,
            },
            status=status.HTTP_200_OK,
        )


class CardAccountExportFileView(APIView):
    """Export (téléchargement) du fichier carte PDF d'une carte (GET)."""
    permission_classes = [IsAdminOrSupervisorOfOrganization]

    def get(self, request, pk):
        org = _org_or_404(request)
        if not org:
            return Response(
                {'detail': 'Aucune organisation.'},
                status=status.HTTP_404_NOT_FOUND,
            )
        card = (
            CardAccount.objects
            .filter(pk=pk, organization=org)
            .select_related('organization')
            .prefetch_related('parents__user')
            .first()
        )
        if not card:
            return Response(
                {'detail': 'Carte introuvable.'},
                status=status.HTTP_404_NOT_FOUND,
            )
        try:
            ensure_card_file(card, force_regenerate=False)
        except Exception as exc:
            return Response(
                {'detail': f"Export du fichier échoué: {str(exc)}"},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if not card.card_file:
            return Response(
                {'detail': 'Fichier carte introuvable.'},
                status=status.HTTP_404_NOT_FOUND,
            )
        file_path = os.path.join(settings.MEDIA_ROOT, card.card_file.name)
        if not os.path.exists(file_path):
            return Response(
                {'detail': 'Fichier carte introuvable sur le disque.'},
                status=status.HTTP_404_NOT_FOUND,
            )
        filename = os.path.basename(file_path)
        return FileResponse(
            open(file_path, 'rb'),
            as_attachment=True,
            filename=filename,
            content_type='application/pdf',
        )


# ═══════════════════════════════════════════════════════════════════════════════
# Staff générique (Vendeurs, Caissiers, Superviseurs)
# ═══════════════════════════════════════════════════════════════════════════════

class _StaffByRoleListView(AdminListCreateView):
    """Base pour lister/créer un membre staff filtré par rôle."""
    list_serializer_class = StaffMemberListSerializer
    detail_serializer_class = StaffMemberDetailSerializer
    staff_role = None  # à surcharger

    def get_queryset(self, org):
        from django.db.models import Q
        _ensure_staff_profiles_for_org_role(org, self.staff_role)
        return (
            StaffProfile.objects
            .filter(
                Q(user__organization_roles__organization=org, user__organization_roles__role=self.staff_role)
            )
            .distinct()
            .select_related('user')
            .order_by('-created_at')
        )

    def filter_search(self, qs, search):
        from django.db.models import Q
        normalized_search = normalize_search_text(search)
        initial_results = qs.filter(
            Q(first_name__icontains=search) |
            Q(last_name__icontains=search) |
            Q(email__icontains=search) |
            Q(employee_id__icontains=search)
        )

        if normalized_search != search.lower():
            all_items = qs.all()
            normalized_ids = [
                item.id for item in all_items
                if (normalized_search in normalize_search_text(item.first_name or '')) or
                   (normalized_search in normalize_search_text(item.last_name or '')) or
                   (normalized_search in normalize_search_text(item.email or '')) or
                   (normalized_search in normalize_search_text(item.employee_id or ''))
            ]
            return qs.filter(Q(id__in=initial_results) | Q(id__in=normalized_ids)).distinct()

        return initial_results

    def post(self, request):
        org = _org_or_404(request)
        if not org:
            return Response({'detail': 'Aucune organisation.'}, status=status.HTTP_404_NOT_FOUND)
        first_name = (request.data.get('first_name') or '').strip()
        last_name = (request.data.get('last_name') or '').strip()
        email = (request.data.get('email') or '').strip().lower()
        employee_id = (request.data.get('employee_id') or '').strip() or None
        notes = (request.data.get('notes') or '').strip() or None
        is_active_raw = request.data.get('is_active', True)
        if isinstance(is_active_raw, str):
            is_active = is_active_raw.strip().lower() in ('1', 'true', 'yes', 'on')
        else:
            is_active = bool(is_active_raw)
        if not first_name or not last_name or not email:
            return Response(
                {'detail': 'Champs requis manquants: prénom, nom, email.'},
                status=status.HTTP_400_BAD_REQUEST,
            )
        user_model = get_user_model()
        user = user_model.objects.filter(email__iexact=email).first()
        if not user:
            password = secrets.token_urlsafe(16)
            try:
                user = user_model.objects.create_user(
                    email=email,
                    first_name=first_name,
                    last_name=last_name,
                    password=password,
                )
            except IntegrityError:
                user = user_model.objects.filter(email__iexact=email).first()
        if not user:
            return Response(
                {'detail': "Impossible de créer l'utilisateur."},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )
        UserOrganizationRole.objects.get_or_create(
            user=user,
            organization=org,
            role=self.staff_role,
        )
        staff_profile, _ = StaffProfile.objects.get_or_create(
            user=user,
            defaults={
                'email': email,
            },
        )
        if employee_id is not None:
            staff_profile.employee_id = employee_id
        if notes is not None:
            staff_profile.notes = notes
        staff_profile.is_active = is_active
        staff_profile.save()
        staff_profile.organizations.add(org)
        serializer = self.detail_serializer_class(staff_profile)
        return Response(serializer.data, status=status.HTTP_201_CREATED)


class _StaffByRoleDetailView(AdminDetailView):
    """Base pour le détail d'un membre staff filtré par rôle."""
    detail_serializer_class = StaffMemberDetailSerializer
    staff_role = None

    def get_object(self, org, pk):
        from django.db.models import Q
        _ensure_staff_profiles_for_org_role(org, self.staff_role)
        return (
            StaffProfile.objects
            .filter(
                Q(pk=pk),
                Q(user__organization_roles__organization=org, user__organization_roles__role=self.staff_role)
            )
            .distinct()
            .first()
        )


# Vendeurs
class VendorListCreateView(_StaffByRoleListView):
    staff_role = UserOrganizationRole.Role.VENDOR


class VendorDetailView(_StaffByRoleDetailView):
    staff_role = UserOrganizationRole.Role.VENDOR


# Caissiers
class CashierListCreateView(_StaffByRoleListView):
    staff_role = UserOrganizationRole.Role.CASHIER


class CashierDetailView(_StaffByRoleDetailView):
    staff_role = UserOrganizationRole.Role.CASHIER


# Superviseurs
class SupervisorListCreateView(_StaffByRoleListView):
    staff_role = UserOrganizationRole.Role.SUPERVISOR


class SupervisorDetailView(_StaffByRoleDetailView):
    staff_role = UserOrganizationRole.Role.SUPERVISOR


# ═══════════════════════════════════════════════════════════════════════════════
# Dashboard statistiques admin
# ═══════════════════════════════════════════════════════════════════════════════
class AdminDashboardStatsView(APIView):
    """Agrège les statistiques globales de l'organisation pour le dashboard admin."""
    permission_classes = [IsAdminOfOrganization]

    def get(self, request):
        org = _org_or_404(request)
        if not org:
            return Response(
                {'detail': 'Aucune organisation.'},
                status=status.HTTP_404_NOT_FOUND,
            )

        now = timezone.now()
        user_id_filter = (request.query_params.get('user_id') or '').strip()
        cash_only = request.query_params.get('cash_only') == '1'
        today_flag = request.query_params.get('today') == '1'
        week_flag = request.query_params.get('week') == '1'
        month_flag = request.query_params.get('month') == '1'
        start_date_str = (request.query_params.get('start_date') or '').strip()
        end_date_str = (request.query_params.get('end_date') or '').strip()
        compare_type = (request.query_params.get('compare') or '').strip().lower()

        today_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
        week_start = today_start - timedelta(days=today_start.weekday())
        month_start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)

        filter_start = None
        filter_end = None
        filtered_meta = None

        def _parse_date(date_str, label, end_of_day=False):
            try:
                parsed = datetime.strptime(date_str, '%Y-%m-%d')
            except ValueError:
                raise ValueError(f"{label} invalide (YYYY-MM-DD).")
            if end_of_day:
                parsed = parsed.replace(hour=23, minute=59, second=59, microsecond=999999)
            else:
                parsed = parsed.replace(hour=0, minute=0, second=0, microsecond=0)
            return timezone.make_aware(parsed)

        if start_date_str or end_date_str:
            try:
                if start_date_str:
                    filter_start = _parse_date(start_date_str, 'start_date')
                if end_date_str:
                    filter_end = _parse_date(end_date_str, 'end_date', end_of_day=True)
                if filter_start and not filter_end:
                    filter_end = filter_start + timedelta(days=1) - timedelta(microseconds=1)
            except ValueError as exc:
                return Response({'detail': str(exc)}, status=status.HTTP_400_BAD_REQUEST)
            filtered_meta = {
                'type': 'custom',
                'start_date': start_date_str or '',
                'end_date': end_date_str or (start_date_str or ''),
            }
        elif today_flag:
            filter_start = today_start
            filtered_meta = {'type': 'today'}
        elif week_flag:
            filter_start = week_start
            filtered_meta = {'type': 'week'}
        elif month_flag:
            filter_start = month_start
            filtered_meta = {'type': 'month'}

        # ── Cartes ────────────────────────────────────────────────────────
        cards_qs = CardAccount.objects.filter(organization=org)
        total_cards = cards_qs.count()
        active_cards = cards_qs.filter(status='active').count()
        balance_agg = cards_qs.aggregate(
            total=Sum('balance'),
            average=Avg('balance'),
        )
        card_status_breakdown = list(
            cards_qs.values('status').annotate(count=Count('id')).order_by('status')
        )
        card_type_breakdown = list(
            cards_qs.values('holder_type').annotate(count=Count('id')).order_by('holder_type')
        )
        
        # Mapping des statuts pour cohérence avec le web
        card_status_stats = {
            "active": next((c["count"] for c in card_status_breakdown if c["status"] == "active"), 0),
            "unassigned": next((c["count"] for c in card_status_breakdown if c["status"] == "unassigned"), 0),
            "deactivated": next((c["count"] for c in card_status_breakdown if c["status"] == "deactivated"), 0),
            "reprint": next((c["count"] for c in card_status_breakdown if c["status"] == "reprint"), 0),
        }

        # ── Ventes (Sale) ────────────────────────────────────────────────
        sales_qs = Sale.objects.filter(card_account__organization=org).filter(
            active_sales_q(),
        )
        if filter_start:
            sales_qs = sales_qs.filter(created_at__gte=filter_start)
        if filter_end:
            sales_qs = sales_qs.filter(created_at__lte=filter_end)
        sales_today = sales_qs.filter(created_at__gte=today_start)
        sales_week = sales_qs.filter(created_at__gte=week_start)
        sales_month = sales_qs.filter(created_at__gte=month_start)

        sales_today_agg = sales_today.aggregate(count=Count('id'), total=Sum('total_amount'))
        sales_week_agg = sales_week.aggregate(count=Count('id'), total=Sum('total_amount'))
        sales_month_agg = sales_month.aggregate(count=Count('id'), total=Sum('total_amount'))

        # Ventes par jour (depuis le début du mois)
        sales_daily_start = month_start if not filter_start else filter_start
        sales_daily = list(
            sales_qs
            .filter(created_at__gte=sales_daily_start)
            .annotate(day=TruncDate('created_at'))
            .values('day')
            .annotate(count=Count('id'), total=Sum('total_amount'))
            .order_by('day')
        )
        sales_daily = [
            {
                'date': entry['day'].strftime('%Y-%m-%d') if entry['day'] else '',
                'label': entry['day'].strftime('%a') if entry['day'] else '',
                'count': entry['count'] or 0,
                'total': float(entry['total'] or 0),
            }
            for entry in sales_daily
        ]

        # ── Recharges ────────────────────────────────────────────────────
        recharges_qs = CardRecharge.objects.filter(
            card_account__organization=org, status='completed',
        )
        if cash_only:
            recharges_qs = recharges_qs.filter(payment_method=CardRecharge.PaymentMethod.CASH)
        if user_id_filter:
            recharges_qs = recharges_qs.filter(created_by_id=user_id_filter)
        if filter_start:
            recharges_qs = recharges_qs.filter(created_at__gte=filter_start)
        if filter_end:
            recharges_qs = recharges_qs.filter(created_at__lte=filter_end)

        recharges_today = recharges_qs.filter(created_at__gte=today_start)
        recharges_week = recharges_qs.filter(created_at__gte=week_start)
        recharges_month = recharges_qs.filter(created_at__gte=month_start)

        recharges_today_agg = recharges_today.aggregate(count=Count('id'), total=Sum('amount'))
        recharges_week_agg = recharges_week.aggregate(count=Count('id'), total=Sum('amount'))
        recharges_month_agg = recharges_month.aggregate(count=Count('id'), total=Sum('amount'))

        # Répartition par méthode de paiement
        recharges_by_method = list(
            recharges_qs.values('payment_method')
            .annotate(count=Count('id'), total=Sum('amount'))
            .order_by('payment_method')
        )

        # Recharges par jour (depuis le début du mois)
        recharges_daily_start = month_start if not filter_start else filter_start
        recharges_daily = list(
            recharges_qs
            .filter(created_at__gte=recharges_daily_start)
            .annotate(day=TruncDate('created_at'))
            .values('day')
            .annotate(count=Count('id'), total=Sum('amount'))
            .order_by('day')
        )
        recharges_daily = [
            {
                'date': entry['day'].strftime('%Y-%m-%d') if entry['day'] else '',
                'label': entry['day'].strftime('%a') if entry['day'] else '',
                'count': entry['count'] or 0,
                'total': float(entry['total'] or 0),
            }
            for entry in recharges_daily
        ]
        # Mise à jour des recharges : statistiques séparées par méthode de paiement (espèces vs mobile)

        recharges_cash_qs = recharges_qs.filter(payment_method=CardRecharge.PaymentMethod.CASH, status="completed")
        recharges_mobile_qs = recharges_qs.filter(payment_method=CardRecharge.PaymentMethod.MOBILE, status="completed")

        recharges_cash_today_agg = recharges_cash_qs.filter(created_at__gte=today_start).aggregate(
            count=Count('id'),
            total=Sum('amount'),
        )
        recharges_cash_week_agg = recharges_cash_qs.filter(created_at__gte=week_start).aggregate(
            count=Count('id'),
            total=Sum('amount'),
        )
        recharges_cash_month_agg = recharges_cash_qs.filter(created_at__gte=month_start).aggregate(
            count=Count('id'),
            total=Sum('amount'),
        )
        recharges_mobile_today_agg = recharges_mobile_qs.filter(created_at__gte=today_start).aggregate(
            count=Count('id'),
            total=Sum('amount'),
        )
        recharges_mobile_week_agg = recharges_mobile_qs.filter(created_at__gte=week_start).aggregate(
            count=Count('id'),
            total=Sum('amount'),
        )
        recharges_mobile_month_agg = recharges_mobile_qs.filter(created_at__gte=month_start).aggregate(
            count=Count('id'),
            total=Sum('amount'),
        )

        recharges_cash_daily = list(
            recharges_cash_qs
            .filter(created_at__gte=recharges_daily_start)
            .annotate(day=TruncDate('created_at'))
            .values('day')
            .annotate(count=Count('id'), total=Sum('amount'))
            .order_by('day')
        )
        recharges_cash_daily = [
            {
                'date': entry['day'].strftime('%Y-%m-%d') if entry['day'] else '',
                'label': entry['day'].strftime('%a') if entry['day'] else '',
                'count': entry['count'] or 0,
                'total': float(entry['total'] or 0),
            }
            for entry in recharges_cash_daily
        ]

        recharges_mobile_daily = list(
            recharges_mobile_qs
            .filter(created_at__gte=recharges_daily_start)
            .annotate(day=TruncDate('created_at'))
            .values('day')
            .annotate(count=Count('id'), total=Sum('amount'))
            .order_by('day')
        )
        recharges_mobile_daily = [
            {
                'date': entry['day'].strftime('%Y-%m-%d') if entry['day'] else '',
                'label': entry['day'].strftime('%a') if entry['day'] else '',
                'count': entry['count'] or 0,
                'total': float(entry['total'] or 0),
            }
            for entry in recharges_mobile_daily
        ]

        # ── Top produits vendus (30 derniers jours) ──────────────────────
        sale_items_qs = SaleItem.objects.filter(
            sale__card_account__organization=org,
        )
        if filter_start:
            sale_items_qs = sale_items_qs.filter(sale__created_at__gte=filter_start)
        else:
            sale_items_qs = sale_items_qs.filter(sale__created_at__gte=month_start)
        if filter_end:
            sale_items_qs = sale_items_qs.filter(sale__created_at__lte=filter_end)

        top_products = list(
            sale_items_qs
            .values('product_stock__product__name')
            .annotate(
                qty=Sum('quantity'),
                revenue=Sum('total_price'),
            )
            .order_by('-qty')[:5]
        )
        top_products_clean = [
            {
                'name': p['product_stock__product__name'] or 'Inconnu',
                'quantity': p['qty'] or 0,
                'revenue': float(p['revenue'] or 0),
            }
            for p in top_products
        ]

        # ── Compteurs modules ────────────────────────────────────────────
        families_count = Family.objects.filter(organization=org).count()
        students_count = StudentProfile.objects.filter(card_account__organization=org).count()
        employees_count = EmployeeProfile.objects.filter(card_account__organization=org).count()
        classrooms_count = Classroom.objects.filter(organization=org).count()

        vendor_ids = UserOrganizationRole.objects.filter(
            organization=org, role=UserOrganizationRole.Role.VENDOR,
        ).values_list('user_id', flat=True)
        vendors_count = StaffProfile.objects.filter(user_id__in=vendor_ids).count()

        cashier_ids = UserOrganizationRole.objects.filter(
            organization=org, role=UserOrganizationRole.Role.CASHIER,
        ).values_list('user_id', flat=True)
        cashiers_count = StaffProfile.objects.filter(user_id__in=cashier_ids).count()

        # ── Transactions récentes ────────────────────────────────────────
        transactions_today = CardTransaction.objects.filter(
            card_account__organization=org, created_at__gte=today_start,
        ).aggregate(
            credits=Sum('amount', filter=Q(transaction_type='credit')),
            debits=Sum('amount', filter=Q(transaction_type='debit')),
            count=Count('id'),
        )

        # ── Comparaison ──────────────────────────────────────────────────
        comparison_data = None
        if compare_type in {'week', 'month'}:
            comparison_qs = Sale.objects.filter(
                card_account__organization=org,
            ).filter(active_sales_q())
            if compare_type == 'week':
                current_start = week_start
                current_end = now
                previous_start = current_start - timedelta(days=7)
                previous_end = current_start
            else:
                current_start = month_start
                current_end = now
                previous_month_last_day = month_start - timedelta(days=1)
                previous_start = previous_month_last_day.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
                previous_end = month_start
            current_total = comparison_qs.filter(
                created_at__gte=current_start,
                created_at__lt=current_end,
            ).aggregate(total=Sum('total_amount'))['total'] or 0
            previous_total = comparison_qs.filter(
                created_at__gte=previous_start,
                created_at__lt=previous_end,
            ).aggregate(total=Sum('total_amount'))['total'] or 0
            growth = 0.0
            if previous_total:
                growth = ((current_total - previous_total) / previous_total) * 100
            comparison_data = {
                'type': compare_type,
                'current': float(current_total),
                'previous': float(previous_total),
                'growth': round(growth, 2),
            }

        # ── Tops dynamiques ─────────────────────────────────────────────
        recharge_user_ids = _recharge_user_ids(org)
        cashiers_top_qs = (
            recharges_qs
            .filter(
                payment_method=CardRecharge.PaymentMethod.CASH,
                created_by_id__in=recharge_user_ids if recharge_user_ids else [],
            )
            .values('created_by_id', 'created_by__first_name', 'created_by__last_name')
            .annotate(count=Count('id'), total=Sum('amount'))
            .order_by('-total')[:5]
        )
        top_cashiers = [
            {
                'user_id': str(entry['created_by_id']) if entry['created_by_id'] else '',
                'full_name': ' '.join(
                    filter(None, [entry['created_by__first_name'], entry['created_by__last_name']])
                ) or 'Inconnu',
                'count': entry['count'] or 0,
                'total': float(entry['total'] or 0),
            }
            for entry in cashiers_top_qs
        ]

        vendors_top_qs = (
            sales_qs
            .filter(vendor__isnull=False)
            .values('vendor_id', 'vendor__first_name', 'vendor__last_name')
            .annotate(count=Count('id'), total=Sum('total_amount'))
            .order_by('-total')[:5]
        )
        top_vendors = [
            {
                'user_id': str(entry['vendor_id']) if entry['vendor_id'] else '',
                'full_name': ' '.join(
                    filter(None, [entry['vendor__first_name'], entry['vendor__last_name']])
                ) or 'Inconnu',
                'count': entry['count'] or 0,
                'total': float(entry['total'] or 0),
            }
            for entry in vendors_top_qs
        ]

        data = {
            'cards': {
                'total': total_cards,
                'active': active_cards,
                'total_balance': float(balance_agg['total'] or 0),
                'average_balance': float(balance_agg['average'] or 0),
                'status_breakdown': card_status_breakdown,
                'type_breakdown': card_type_breakdown,
            },
            'sales': {
                'today': {
                    'count': sales_today_agg['count'] or 0,
                    'total': float(sales_today_agg['total'] or 0),
                },
                'week': {
                    'count': sales_week_agg['count'] or 0,
                    'total': float(sales_week_agg['total'] or 0),
                },
                'month': {
                    'count': sales_month_agg['count'] or 0,
                    'total': float(sales_month_agg['total'] or 0),
                },
                'daily': sales_daily,
            },
            'recharges': {
                'today': {
                    'count': recharges_today_agg['count'] or 0,
                    'total': float(recharges_today_agg['total'] or 0),
                },
                'week': {
                    'count': recharges_week_agg['count'] or 0,
                    'total': float(recharges_week_agg['total'] or 0),
                },
                'month': {
                    'count': recharges_month_agg['count'] or 0,
                    'total': float(recharges_month_agg['total'] or 0),
                },
                'by_method': recharges_by_method,
                'daily': recharges_daily,
                'cash': {
                    'today': {
                        'count': recharges_cash_today_agg['count'] or 0,
                        'total': float(recharges_cash_today_agg['total'] or 0),
                    },
                    'week': {
                        'count': recharges_cash_week_agg['count'] or 0,
                        'total': float(recharges_cash_week_agg['total'] or 0),
                    },
                    'month': {
                        'count': recharges_cash_month_agg['count'] or 0,
                        'total': float(recharges_cash_month_agg['total'] or 0),
                    },
                    'daily': recharges_cash_daily,
                },
                'mobile': {
                    'today': {
                        'count': recharges_mobile_today_agg['count'] or 0,
                        'total': float(recharges_mobile_today_agg['total'] or 0),
                    },
                    'week': {
                        'count': recharges_mobile_week_agg['count'] or 0,
                        'total': float(recharges_mobile_week_agg['total'] or 0),
                    },
                    'month': {
                        'count': recharges_mobile_month_agg['count'] or 0,
                        'total': float(recharges_mobile_month_agg['total'] or 0),
                    },
                    'daily': recharges_mobile_daily,
                },
            },
            'top_products': top_products_clean,
            'top_cashiers': top_cashiers,
            'top_vendors': top_vendors,
            'modules': {
                'families': families_count,
                'students': students_count,
                'employees': employees_count,
                'classrooms': classrooms_count,
                'vendors': vendors_count,
                'cashiers': cashiers_count,
            },
            'transactions_today': {
                'count': transactions_today['count'] or 0,
                'credits': float(transactions_today['credits'] or 0),
                'debits': float(transactions_today['debits'] or 0),
            },
        }

        if comparison_data:
            data['comparison'] = comparison_data
        if filtered_meta:
            data['filtered'] = filtered_meta

        return Response(data)


class AdminCashierRechargeStatsView(APIView):
    """Retourne les stats de recharges agrégées par les operateurs, filtrables par période et par operateur."""
    permission_classes = [IsAdminOfOrganization]

    def get(self, request):
        org = _org_or_404(request)
        if not org:
            return Response(
                {'detail': 'Aucune organisation.'},
                status=status.HTTP_404_NOT_FOUND,
            )

        now = timezone.now()
        today_flag = request.query_params.get('today') == '1'
        week_flag = request.query_params.get('week') == '1'
        month_flag = request.query_params.get('month') == '1'
        date_str = (request.query_params.get('date') or '').strip()
        datetime_str = (request.query_params.get('datetime') or '').strip()
        requested_user_id = (request.query_params.get('cashier_id') or '').strip()
        payment_method_raw = (request.query_params.get('payment_method') or '').strip().lower()

        payment_method = CardRecharge.PaymentMethod.CASH
        if payment_method_raw:
            if payment_method_raw == CardRecharge.PaymentMethod.CASH:
                payment_method = CardRecharge.PaymentMethod.CASH
            elif payment_method_raw == CardRecharge.PaymentMethod.MOBILE:
                payment_method = CardRecharge.PaymentMethod.MOBILE
            else:
                return Response(
                    {'detail': 'payment_method doit être cash ou mobile.'},
                    status=status.HTTP_400_BAD_REQUEST,
                )

        created_from = None
        created_to = None

        if datetime_str:
            try:
                parsed_dt = datetime.fromisoformat(datetime_str)
                created_from = timezone.make_aware(parsed_dt)
                created_to = created_from + timedelta(minutes=1)
            except ValueError:
                return Response(
                    {'detail': 'datetime doit être au format ISO 8601.'},
                    status=status.HTTP_400_BAD_REQUEST,
                )
        elif date_str:
            try:
                parsed_date = datetime.fromisoformat(date_str)
            except ValueError:
                return Response(
                    {'detail': 'date doit être au format ISO 8601 (YYYY-MM-DD).'},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            created_from = timezone.make_aware(parsed_date.replace(hour=0, minute=0, second=0, microsecond=0))
            created_to = created_from + timedelta(days=1)
        elif today_flag:
            created_from = now.replace(hour=0, minute=0, second=0, microsecond=0)
            created_to = created_from + timedelta(days=1)
        elif week_flag:
            week_start = now - timedelta(days=now.weekday())
            created_from = week_start.replace(hour=0, minute=0, second=0, microsecond=0)
            created_to = created_from + timedelta(days=7)
        elif month_flag:
            month_start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
            if month_start.month == 12:
                next_month = month_start.replace(year=month_start.year + 1, month=1)
            else:
                next_month = month_start.replace(month=month_start.month + 1)
            created_from = month_start
            created_to = next_month

        recharge_user_ids = _recharge_user_ids(org)
        if not recharge_user_ids:
            return Response([])

        if requested_user_id:
            try:
                user_uuid = UUID(requested_user_id)
            except ValueError:
                return Response(
                    {'detail': 'cashier_id doit être un UUID valide.'},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            if user_uuid not in recharge_user_ids:
                return Response([])
            recharge_user_ids = [user_uuid]

        operator_labels = _get_operator_labels(recharge_user_ids, default_label='Caissier')

        results = []
        for uid in recharge_user_ids:
            uid_str = str(uid)
            results.append({
                'user_id': uid_str,
                'user_name': operator_labels.get(uid_str, 'Caissier inconnu'),
                'count': 0,
                'total': 0,
                'day': '',
                'hours': '',
            })

        stats_qs = (
            CardRecharge.objects
            .filter(
                card_account__organization=org,
                created_by_id__in=recharge_user_ids,
                status='completed',
            )
            .exclude(created_by__isnull=True)
        )
        if payment_method_raw:
            stats_qs = stats_qs.filter(payment_method=payment_method)

        if created_from and created_to:
            stats_qs = stats_qs.filter(created_at__gte=created_from, created_at__lt=created_to)

        stats_qs = (
            stats_qs
            .values('created_by_id')
            .annotate(
                count=Count('id'),
                total=Sum('amount'),
                last_recharge=Max('created_at'),
            )
            .order_by('-total')
        )

        stats_by_user = {}
        for entry in stats_qs:
            uid = str(entry['created_by_id'])
            last_dt = entry.get('last_recharge')
            if last_dt:
                last_dt_local = timezone.localtime(last_dt)
                day_value = last_dt_local.strftime('%d/%m/%Y')
                hours_value = last_dt_local.strftime('%H:%M')
            else:
                day_value = ''
                hours_value = ''
            stats_by_user[uid] = {
                'count': int(entry.get('count') or 0),
                'total': float(entry.get('total') or 0),
                'day': day_value,
                'hours': hours_value,
            }

        for result in results:
            uid = result['user_id']
            if uid in stats_by_user:
                result.update(stats_by_user[uid])

        results.sort(key=lambda r: r['total'], reverse=True)

        return Response(results)


class AdminSalesStatsView(APIView):
    """Retourne les stats de ventes agrégées par les operateurs, filtrables par période et par operateur."""
    permission_classes = [IsAdminOfOrganization]

    def get(self, request):
        org = _org_or_404(request)
        if not org:
            return Response(
                {'detail': 'Aucune organisation.'},
                status=status.HTTP_404_NOT_FOUND,
            )

        now = timezone.now()
        today_flag = request.query_params.get('today') == '1'
        week_flag = request.query_params.get('week') == '1'
        month_flag = request.query_params.get('month') == '1'
        date_str = (request.query_params.get('date') or '').strip()
        datetime_str = (request.query_params.get('datetime') or '').strip()
        requested_user_id = (
            request.query_params.get('vendor_id')
            or request.query_params.get('operator_id')
            or request.query_params.get('cashier_id')
            or ''
        ).strip()

        created_from = None
        created_to = None

        if datetime_str:
            try:
                parsed_dt = datetime.fromisoformat(datetime_str)
                created_from = timezone.make_aware(parsed_dt)
                created_to = created_from + timedelta(minutes=1)
            except ValueError:
                return Response(
                    {'detail': 'datetime doit être au format ISO 8601.'},
                    status=status.HTTP_400_BAD_REQUEST,
                )
        elif date_str:
            try:
                parsed_date = datetime.fromisoformat(date_str)
            except ValueError:
                return Response(
                    {'detail': 'date doit être au format ISO 8601 (YYYY-MM-DD).'},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            created_from = timezone.make_aware(parsed_date.replace(hour=0, minute=0, second=0, microsecond=0))
            created_to = created_from + timedelta(days=1)
        elif today_flag:
            created_from = now.replace(hour=0, minute=0, second=0, microsecond=0)
            created_to = created_from + timedelta(days=1)
        elif week_flag:
            week_start = now - timedelta(days=now.weekday())
            created_from = week_start.replace(hour=0, minute=0, second=0, microsecond=0)
            created_to = created_from + timedelta(days=7)
        elif month_flag:
            month_start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
            if month_start.month == 12:
                next_month = month_start.replace(year=month_start.year + 1, month=1)
            else:
                next_month = month_start.replace(month=month_start.month + 1)
            created_from = month_start
            created_to = next_month

        sale_user_ids = _sale_user_ids(org)
        if not sale_user_ids:
            return Response([])

        if requested_user_id:
            try:
                user_uuid = UUID(requested_user_id)
            except ValueError:
                return Response(
                    {'detail': 'vendor_id doit être un UUID valide.'},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            if user_uuid not in sale_user_ids:
                return Response([])
            sale_user_ids = [user_uuid]

        operator_labels = _get_operator_labels(sale_user_ids, default_label='Opérateur')

        results = []
        for uid in sale_user_ids:
            uid_str = str(uid)
            results.append({
                'user_id': uid_str,
                'user_name': operator_labels.get(uid_str, 'Opérateur inconnu'),
                'count': 0,
                'total': 0,
                'day': '',
                'hours': '',
            })

        stats_qs = (
            Sale.objects
            .filter(
                card_account__organization=org,
                vendor_id__in=sale_user_ids,
            )
            .exclude(vendor_id__isnull=True)
        )
        stats_qs = stats_qs.filter(active_sales_q())

        if created_from and created_to:
            stats_qs = stats_qs.filter(created_at__gte=created_from, created_at__lt=created_to)

        stats_qs = (
            stats_qs
            .values('vendor_id')
            .annotate(
                count=Count('id'),
                total=Sum('total_amount'),
                last_sale=Max('created_at'),
            )
            .order_by('-total')
        )

        stats_by_user = {}
        for entry in stats_qs:
            uid = str(entry['vendor_id'])
            last_dt = entry.get('last_sale')
            if last_dt:
                last_dt_local = timezone.localtime(last_dt)
                day_value = last_dt_local.strftime('%d/%m/%Y')
                hours_value = last_dt_local.strftime('%H:%M')
            else:
                day_value = ''
                hours_value = ''
            stats_by_user[uid] = {
                'count': int(entry.get('count') or 0),
                'total': float(entry.get('total') or 0),
                'day': day_value,
                'hours': hours_value,
            }

        for result in results:
            uid = result['user_id']
            if uid in stats_by_user:
                result.update(stats_by_user[uid])

        results.sort(key=lambda r: r['total'], reverse=True)

        return Response(results)


class AdminCashierOptionsView(APIView):
    """Retourne la liste complète des operateurs (id + nom) pour alimenter les filtres."""
    permission_classes = [IsAdminOfOrganization]

    def get(self, request):
        org = _org_or_404(request)
        if not org:
            return Response({'detail': 'Aucune organisation.'}, status=status.HTTP_404_NOT_FOUND)

        recharge_user_ids = _recharge_user_ids(org)
        if not recharge_user_ids:
            return Response([])

        labels_by_user = _get_operator_labels(recharge_user_ids, default_label='Opérateur')

        options = [
            {'id': user_id, 'full_name': label}
            for user_id, label in sorted(labels_by_user.items(), key=lambda item: item[1].lower())
        ]

        return Response(options)


def _format_stats_period(created_from, created_to):
    created_from_local = timezone.localtime(created_from)
    created_to_local = timezone.localtime(created_to)
    delta = created_to_local - created_from_local
    if delta <= timedelta(hours=1):
        day_label = created_from_local.strftime('%d/%m/%Y')
        hours_label = f"{created_from_local.strftime('%H:%M')} - {created_to_local.strftime('%H:%M')}"
    elif delta <= timedelta(days=1):
        day_label = created_from_local.strftime('%d/%m/%Y')
        hours_label = 'Toute la journée'
    else:
        day_label = f"{created_from_local.strftime('%d/%m/%Y')} – {created_to_local.strftime('%d/%m/%Y')}"
        hours_label = 'Toutes heures'
    return day_label, hours_label


def _get_operator_labels(user_ids, default_label='Opérateur'):
    """Retourne un dict {user_id_str: label} pour tous les user_ids donnés."""
    if not user_ids:
        return {}
    UserModel = get_user_model()
    users = UserModel.objects.filter(id__in=user_ids)
    profiles = StaffProfile.objects.filter(user_id__in=user_ids)
    labels = {}
    for user in users:
        first = (getattr(user, 'first_name', '') or '').strip()
        last = (getattr(user, 'last_name', '') or '').strip()
        fallback = (getattr(user, 'email', '') or getattr(user, 'username', '') or '').strip()
        label = _format_operator_label(first, last, fallback, default_label=default_label)
        labels[str(user.id)] = label
    for profile in profiles:
        uid = str(profile.user_id)
        if uid in labels:
            continue
        first = (profile.first_name or '').strip()
        last = (profile.last_name or '').strip()
        fallback = (profile.email or profile.employee_id or '').strip()
        label = _format_operator_label(first, last, fallback, default_label=default_label)
        labels[uid] = label
    return labels


def _format_operator_label(first_name, last_name, fallback_value, default_label='Opérateur'):
    """Construit un libellé lisible pour les opérateurs (rôle + matricule)."""
    first = (first_name or '').strip()
    last = (last_name or '').strip()
    fallback = (fallback_value or '').strip()

    if first and first.isdigit():
        number = first.zfill(4)
        role_label = last or fallback or default_label
        return f"{role_label.strip()} {number}".strip()

    if first and last:
        return f"{first} {last}".strip()

    if first:
        return first

    if last:
        return last

    return fallback or default_label
