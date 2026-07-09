from django.core.mail import EmailMessage
from django.utils.dateparse import parse_date
from django.http import HttpResponse, HttpResponseBadRequest
from collections import defaultdict, deque
import os
from django.http import HttpResponse, FileResponse
from io import BytesIO
import tempfile
import zipfile

from base.services.data_export_cron import export_finances_as_zip
from organizations.shell import reset_employee_password, reset_parent_password, reset_student_password
from organizations.utils import bulk_generate_card_for_profile, create_parent_access
from .services.credentials_generator import (
    generate_parent_identifier,
    generate_password,
    generate_parent_invitation_pdf,
    get_next_parent_serial
)
from accounts.models import CustomUser, UserOrganizationRole
from django.shortcuts import redirect
from django.urls import reverse
from django.db import transaction
from django.http import HttpResponse
from django.db.models import (
    Count, Sum, Avg, DecimalField
)
from decimal import Decimal
from datetime import timedelta
from django.utils import timezone
from django.db.models.functions import Coalesce
from django.contrib import messages
from django.http import HttpResponseForbidden
from django.views.decorators.http import require_POST
from django.views.generic import CreateView, UpdateView
from django.urls import reverse_lazy
from base.views import BaseListView, BaseDetailView, BaseModelView
from cards.models import CardAccount, CardPurchase, CardRecharge, CardTransaction
from stores.models import Sale
from utils import cfa_format
from .models import *
from django.utils.translation import gettext as _
from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, redirect, render
from django.db import models
from accounts.models import UserOrganizationRole

from django.utils import translation


@login_required(login_url='accounts:login')
def parent_debug(request):
    """Vue de debug pour vérifier les relations parent-enfants"""
    user = request.user

    try:
        parent_profile = user.parent_profile
    except AttributeError:
        return HttpResponse("User has no parent_profile")

    # Debug info
    families = parent_profile.families.all()
    debug_info = f"""
    <h1>Parent Debug Info</h1>
    <p><strong>Parent:</strong> {parent_profile}</p>
    <p><strong>Families count:</strong> {families.count()}</p>
    <ul>
    """

    for family in families:
        students = family.students.all()
        debug_info += f"<li><strong>Family:</strong> {family.name}<ul>"
        for student in students:
            card = student.card_account
            debug_info += f"<li>Student: {student.first_name} {student.last_name} - Card: {card.card_number if card else 'No card'}</li>"
        debug_info += "</ul></li>"

    debug_info += "</ul>"

    from cards.models import CardAccount
    children = StudentProfile.objects.filter(families__in=families).distinct()
    children_ids = children.values_list('id', flat=True)
    children_card_accounts = CardAccount.objects.filter(
        student__id__in=children_ids).distinct()

    debug_info += f"""
    <p><strong>Children count:</strong> {children.count()}</p>
    <p><strong>Children card accounts count:</strong> {children_card_accounts.count()}</p>
    <ul>
    """
    for card in children_card_accounts:
        debug_info += f"<li>Card: {card.card_number} - Student: {card.student}</li>"

    debug_info += "</ul>"

    return HttpResponse(debug_info)


@login_required(login_url='accounts:login')
def parent_dashboard(request):
    """
    Parent-specific dashboard.
    Shows only the children and card accounts linked to the logged-in parent.
    """
    user = request.user
    profile = getattr(user, "profile", None)
    org = getattr(profile, "current_organization", None)

    # Check that the user has a parent profile
    try:
        parent_profile = user.parent_profile
    except AttributeError:
        messages.error(request, "You don't have a parent profile.")
        return redirect("base:home")

    # Get the families associated with the parent
    families = parent_profile.families.all()

    # Get the children via these families
    students = StudentProfile.objects.filter(
        families__in=families
    ).distinct()

    # Get the card accounts of the parent's children
    student_ids = students.values_list('id', flat=True)
    children_card_accounts = CardAccount.objects.filter(
        student__id__in=student_ids
    ).distinct()
    # children_card_accounts = parent_profile.card_accounts.all()

    # Card account statistics for the children
    total_balance = sum(card.balance for card in children_card_accounts)
    total_cards = children_card_accounts.count()

    # Recent purchases of children (last 5)
    from cards.models import CardPurchase
    recent_purchases = CardPurchase.objects.filter(
        sale__card_account__in=children_card_accounts
    ).select_related(
        'sale', 'sale__store', 'sale__card_account'
    ).prefetch_related(
        'items__sale_item__product_stock__product'
    ).order_by('-created_at')

    # Recent recharges of children (last 5)
    recent_recharges = CardRecharge.objects.filter(
        card_account__in=children_card_accounts, status='completed'
    ).select_related('card_account').order_by('-created_at')

    # ✅ Apply filter only if not None
    first_login = user.first_login
    if first_login:
        recent_purchases = recent_purchases.filter(
            created_at__gte=first_login)[:5]
        recent_recharges = recent_recharges.filter(
            created_at__gte=first_login)[:5]

    context = {
        "active_page": "parent_dashboard",
        "model_icon": "fa-solid fa-home",
        "title": _("Dashboard"),
        "subtitle": _("View information about your children and their card accounts"),
        "header_paragraph": _("Welcome to your parent dashboard. Here you can view your children's information and their card accounts."),
        "parent_profile": parent_profile,
        "card_accounts": children_card_accounts,
        "families": families,
        "students": students,
        "total_balance": total_balance,
        "total_cards": total_cards,
        "recent_purchases": recent_purchases,
        "recent_recharges": recent_recharges,
    }

    return render(request, "organization/parent/dashboard.html", context)


@login_required(login_url='accounts:login')
def parent_child_transactions(request, card_account_id):
    """
    Display all transactions (purchases) for a specific child's card account.
    Only accessible by the parent of that child.
    """
    user = request.user

    # Check that the user has a parent profile
    try:
        parent_profile = user.parent_profile
    except AttributeError:
        messages.error(request, "You don't have a parent profile.")
        return redirect("base:home")

    # Get the card account
    card_account = get_object_or_404(CardAccount, id=card_account_id)

    # Verify that this card account belongs to one of the parent's children
    families = parent_profile.families.all()
    students = StudentProfile.objects.filter(families__in=families).distinct()
    student_ids = students.values_list('id', flat=True)

    # Check if the card account belongs to one of the parent's children
    if not card_account.student or card_account.student.id not in student_ids:
        messages.error(
            request, "You don't have permission to view this card account.")
        return redirect("organizations:parent-dashboard")

    # Get all purchases for this card account
    purchases = CardPurchase.objects.filter(
        sale__card_account=card_account
    ).select_related(
        'sale', 'sale__store'
    ).prefetch_related(
        'items__sale_item__product_stock__product'
    ).order_by('-created_at')

    context = {
        "active_page": "parent_dashboard",
        "model_icon": "fa-solid fa-shopping-cart",
        "title": f"Transactions - {card_account.holder_first_name} {card_account.holder_last_name}",
        "subtitle": f"{_('Card Number')} : {card_account.card_number}",
        "header_paragraph": f"Historique complet des transactions effectuées avec cette carte.",
        "card_account": card_account,
        "purchases": purchases,
    }

    return render(request, "organization/parent/child_transactions.html", context)


@login_required(login_url='accounts:login')
def organization_dashboard(request):
    current_lang = translation.get_language()
    print("Current language:", current_lang)
    user = request.user
    profile = getattr(user, "profile", None)
    org = getattr(profile, "current_organization", None)

    header_paragraph = _(
        "Welcome to the organization dashboard, where you can monitor and manage "
        "all aspects of your organization's operations. From tracking card accounts, "
        "families, students, and employees to reviewing transactions and recharges, "
        "this dashboard provides a clear overview to help you make informed decisions."
    )

    # Default values
    total_cards = 0
    active_cards = 0
    total_balance = 0
    total_recharges = 0
    total_transactions = 0
    total_families = 0
    total_parents = 0
    total_students = 0
    total_employees = 0

    if org:
        # Base queryset for reuse
        card_accounts = CardAccount.objects.filter(organization=org)

        # Card metrics
        total_cards = card_accounts.count()
        active_cards = card_accounts.filter(status="active").count()
        total_balance = card_accounts.aggregate(
            total_balance=Sum("balance")
        )["total_balance"] or 0

        # Recharge & transaction metrics
        total_recharges = CardRecharge.objects.filter(
            card_account__organization=org
        ).count()

        total_transactions = CardTransaction.objects.filter(
            card_account__organization=org
        ).count()

        # Employees (for all organizations)
        total_employees = EmployeeProfile.objects.filter(
            card_account__organization=org
        ).count()

        # Organization-type specific metrics
        if org.organization_type == Organization.OrganizationType.SCHOOL:

            total_families = Family.objects.filter(organization=org).count()

            total_parents = ParentProfile.objects.filter(
                card_accounts__organization=org
            ).distinct().count()

            total_students = StudentProfile.objects.filter(
                card_account__organization=org
            ).count()

    now = timezone.now()
    start_of_day = now.replace(hour=0, minute=0, second=0, microsecond=0)

    # ==========================
    # TOTAL CLIENTS
    # ==========================
    parents_count = ParentProfile.objects.filter(
        card_accounts__organization=org
    ).distinct().count()

    students_count = StudentProfile.objects.filter(
        card_account__organization=org
    ).count()

    employees_count = EmployeeProfile.objects.filter(
        card_account__organization=org
    ).count()

    total_clients = parents_count + students_count + employees_count

    # ==========================
    # ACTIVE CARDS %
    # ==========================
    total_cards = CardAccount.objects.filter(
        organization=org
    ).count()

    active_cards = CardAccount.objects.filter(
        organization=org,
        status="active"
    ).count()

    active_cards_percentage = (
        round((active_cards / total_cards) * 100, 1)
        if total_cards else 0
    )

    # ==========================
    # TOTAL BALANCE
    # ==========================
    total_balance = CardAccount.objects.filter(
        organization=org
    ).aggregate(total=Sum("balance"))["total"] or Decimal("0.00")

    # ==========================
    # TODAY RECHARGES
    # ==========================
    today_recharges = CardRecharge.objects.filter(
        card_account__organization=org,
        created_at__gte=start_of_day
    ).aggregate(
        total=Sum("amount")
    )["total"] or Decimal("0.00")

    # ==========================
    # TODAY SALES
    # ==========================
    today_sales = Sale.objects.filter(
        card_account__organization=org,
        created_at__gte=start_of_day
    ).aggregate(
        total=Sum("total_amount")
    )["total"] or Decimal("0.00")

    # ==========================
    # NET FLOW
    # ==========================
    net_flow = today_recharges - today_sales

    # ==========================
    # KPI DATA GROUPS
    # ==========================
    data_groups = [
        # Total Clients
        (
            _("Total Clients"),
            total_clients,
            "fa-users",
            "pink"
        ),
        # Active Cards %
        (
            _("Active Cards"),
            f"{active_cards}",
            "fa-credit-card",
            "blue"
        ),
        # Total Balance Held
        (
            _("Total Balance"),
            cfa_format(total_balance),
            "fa-dollar-sign",
            "green"
        ),
        # Today's Recharges
        (
            _("Today's Recharges"),
            cfa_format(today_recharges),
            "fa-circle-dollar-to-slot",
            "yellow"
        ),
        # Today's Sales
        (
            _("Today's Sales"),
            cfa_format(today_sales),
            "fa-money-bill-transfer",
            "purple"
        ),
        # Net Flow
        (
            _("Net Flow"),
            cfa_format(net_flow),
            "fa-chart-line",
            "orange"
        ),
    ]
    context = {
        "active_page": "organization_page",
        "model_icon": "fa-solid fa-building",
        "header_paragraph": header_paragraph,
        "title": _("Organization Dashboard"),
        "subtitle": _("Overview of your organization's operations"),
        "total_cards": total_cards,
        "active_cards": active_cards,
        "total_recharges": total_recharges,
        "total_transactions": total_transactions,
        "total_families": total_families,
        "total_parents": total_parents,
        "total_students": total_students,
        "total_employees": total_employees,
        "data_groups": data_groups,
    }

    return render(request, "organization/dashboard.html", context)


@login_required(login_url='accounts:login')
def client_analytics(request):
    user = request.user
    org = getattr(getattr(user, "profile", None), "current_organization", None)

    if not org:
        return render(request, "organization/analytics/client.html", {"error": _("No organization selected.")})

    now = timezone.now()
    start_of_day = now.replace(hour=0, minute=0, second=0, microsecond=0)
    start_of_month = now.replace(
        day=1, hour=0, minute=0, second=0, microsecond=0)

    # =========================================================
    # CLIENT TYPE BREAKDOWN (PIE CHART)
    # =========================================================
    parents_count = ParentProfile.objects.filter(
        card_accounts__organization=org
    ).distinct().count()

    students_count = StudentProfile.objects.filter(
        card_account__organization=org
    ).count()

    employees_count = EmployeeProfile.objects.filter(
        card_account__organization=org
    ).count()

    total_clients = parents_count + students_count + employees_count

    # =========================================================
    # NEW CLIENTS TREND (LAST 30 DAYS - LINE GRAPH)
    # =========================================================
    start_date = now.date() - timedelta(days=30)
    date_list = [start_date + timedelta(days=i) for i in range(31)]

    parent_growth = {d: 0 for d in date_list}
    student_growth = {d: 0 for d in date_list}
    employee_growth = {d: 0 for d in date_list}

    parent_qs = ParentProfile.objects.filter(
        card_accounts__organization=org,
        created_at__date__gte=start_date
    ).values("created_at__date").annotate(count=Count("id"))

    student_qs = StudentProfile.objects.filter(
        card_account__organization=org,
        created_at__date__gte=start_date
    ).values("created_at__date").annotate(count=Count("id"))

    employee_qs = EmployeeProfile.objects.filter(
        card_account__organization=org,
        created_at__date__gte=start_date
    ).values("created_at__date").annotate(count=Count("id"))

    for obj in parent_qs:
        parent_growth[obj["created_at__date"]] = obj["count"]

    for obj in student_qs:
        student_growth[obj["created_at__date"]] = obj["count"]

    for obj in employee_qs:
        employee_growth[obj["created_at__date"]] = obj["count"]

    growth_dates = [d.strftime("%Y-%m-%d") for d in date_list]
    parent_growth_data = [parent_growth[d] for d in date_list]
    student_growth_data = [student_growth[d] for d in date_list]
    employee_growth_data = [employee_growth[d] for d in date_list]

    # =========================================================
    # CLIENT FINANCIAL BEHAVIOR
    # =========================================================
    client_balances = CardAccount.objects.filter(
        organization=org
    ).aggregate(
        total_balance=Sum("balance"),
        avg_balance=Avg("balance")
    )

    today_recharges = CardRecharge.objects.filter(
        card_account__organization=org,
        created_at__gte=start_of_day
    ).aggregate(
        count=Count("id"),
        amount=Sum("amount")
    )

    monthly_recharges = CardRecharge.objects.filter(
        card_account__organization=org,
        created_at__gte=start_of_month
    ).aggregate(
        count=Count("id"),
        amount=Sum("amount")
    )

    # =========================================================
    # TOP CLIENTS BY BALANCE
    # =========================================================
    top_clients = CardAccount.objects.filter(
        organization=org
    ).order_by("-balance")[:10]

    top_clients_total = sum((c.balance for c in top_clients), Decimal("0.00"))

    top_clients_average = (
        top_clients_total / Decimal(len(top_clients))
        if top_clients else Decimal("0.00")
    )

    # =========================================================
    # TOP SPENDERS
    # =========================================================
    top_spenders = list(
        CardAccount.objects.filter(
            organization=org
        ).annotate(
            total_spent=Coalesce(
                Sum("purchases__total_amount", output_field=DecimalField()),
                Decimal("0.00"),
                output_field=DecimalField(),
            )
        )
        .order_by("-total_spent")
        .values("holder_first_name", "holder_last_name", "total_spent")[:10]
    )

    top_spenders_total = sum(
        (c["total_spent"] for c in top_spenders),
        Decimal("0.00")
    )

    top_spenders_average = (
        top_spenders_total / Decimal(len(top_spenders))
        if top_spenders else Decimal("0.00")
    )

    # =========================================================
    # CONTEXT
    # =========================================================
    context = {
        "active_page": "organization_page",
        "model_icon": "fa-solid fa-users",
        "title": _("Clients Analytics"),
        "subtitle": _("Detailed insights into client distribution and behavior"),

        # Breakdown
        "total_clients": total_clients,
        "parents_count": parents_count,
        "students_count": students_count,
        "employees_count": employees_count,

        # Growth chart
        "growth_dates": growth_dates,
        "parent_growth": parent_growth_data,
        "student_growth": student_growth_data,
        "employee_growth": employee_growth_data,

        # Financial
        "client_balances": client_balances,
        "today_recharges": today_recharges,
        "monthly_recharges": monthly_recharges,

        # Rankings
        "top_clients": top_clients,
        "top_clients_average": top_clients_average,
        "top_clients_total": top_clients_total,

        "top_spenders": top_spenders,
        "top_spenders_average": top_spenders_average,
        "top_spenders_total": top_spenders_total,
    }

    if not user.is_admin_in(user.profile.current_organization):
        context["active_page"] == "organization_page"

    return render(request, "organization/analytics/client.html", context)


@login_required(login_url='accounts:login')
def cardholder_dashboard(request):
    user = request.user

    # ✅ Get card account (student or employee)
    card_account = None

    if hasattr(user, "student_profile") and user.student_profile.card_account:
        card_account = user.student_profile.card_account

    elif hasattr(user, "employee_profile") and user.employee_profile.card_account:
        card_account = user.employee_profile.card_account

    # ❌ No card → show page
    if not card_account:
        return render(request, "cards/no_card.html", {
            "title": _("No Card Account"),
            "message": _("You have no attributed card."),
        })

    # ✅ Purchases
    recent_purchases = CardPurchase.objects.filter(
        sale__card_account=card_account
    ).select_related(
        'sale', 'sale__store'
    ).prefetch_related(
        'items__sale_item__product_stock__product'
    ).order_by('-created_at')

    # ✅ Recharges
    recent_recharges = CardRecharge.objects.filter(
        card_account=card_account,
        status='completed'
    ).select_related(
        'card_account'
    ).order_by('-created_at')

    # ✅ Filter since first login
    if user.first_login:
        recent_purchases = recent_purchases.filter(
            created_at__gte=user.first_login
        )[:5]

        recent_recharges = recent_recharges.filter(
            created_at__gte=user.first_login
        )[:5]
    else:
        recent_purchases = recent_purchases[:5]
        recent_recharges = recent_recharges[:5]

    # ✅ Stats (single card)
    total_balance = card_account.balance

    context = {
        "active_page": "cardholder_dashboard",
        "model_icon": "fa-solid fa-credit-card",
        "title": _("Dashboard"),
        "subtitle": _("View your card activity and balance"),
        "header_paragraph": _("Welcome to your dashboard. Here you can track your card usage."),

        # data
        "card_account": card_account,
        "total_balance": total_balance,
        "recent_purchases": recent_purchases,
        "recent_recharges": recent_recharges,
    }

    return render(request, "organization/cardholder/dashboard.html", context)


# ------------------------------------------------- Context views -------------------------------------------------
@login_required(login_url="accounts:login")
def switch_organization(request, pk):
    user = request.user

    try:
        profile = user.profile
    except AttributeError:
        return HttpResponseForbidden("User profile not found.")

    # SUPERUSER → can switch to any organization
    if user.is_superuser:
        org = get_object_or_404(Organization, id=pk)

    # Privileged users → check role-based allowed orgs
    elif user.is_privileged_in(user.profile.current_organization):
        if user.role == user.Role.SUPERADMIN:
            org = get_object_or_404(Organization, id=pk)
        else:
            org = get_object_or_404(
                Organization,
                id=pk,
                admins=user,  # related_name="admins"
            )

    # Non-privileged users → locked to their current org
    else:
        if profile.current_organization_id != pk:
            return HttpResponseForbidden("You cannot switch organization.")
        org = profile.current_organization

    # Set the organization
    profile.current_organization = org
    profile.save(update_fields=['current_organization'])

    messages.success(
        request,
        f"Successfully switched organization to {org.name}."
    )

    return redirect("base:home")


# -------------------------------
# Organization views
# -------------------------------
class OrganizationListView(BaseListView):
    model = Organization
    template_name = 'generic/index.html'
    partial_parent_directory = 'generic'
    context_object_name = 'objects'
    active_page = 'organizations_page'
    title = _("Organizations")
    subtitle = _("Manage organizations")
    header_paragraph = _("""
        View and manage all organizations (schools, companies, etc.) in the system.
        You can filter, search, and sort organizations by name, type, or status.
    """)
    object_crud_link = "organizations:organization-create"
    object_crud_via_htmx = False

    def get_queryset(self):
        queryset = super().get_queryset()

        # Optional filters
        name = self.request.GET.get("name")
        organization_type = self.request.GET.get("organization_type")
        active = self.request.GET.get("is_active")

        if name:
            queryset = queryset.filter(name__icontains=name)
        if organization_type:
            queryset = queryset.filter(organization_type=organization_type)
        if active in ["true", "false"]:
            queryset = queryset.filter(is_active=(active == "true"))

        return queryset

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        queryset = self.get_queryset()

        context['organization_types'] = list(
            Organization.OrganizationType.choices)
        context['data_groups'] = [
            (_("Active Organizations"), queryset.filter(
                is_active=True).count(), "fa-solid fa-check-circle", "green"),
            (_("Inactive Organizations"), queryset.filter(
                is_active=False).count(), "fa-solid fa-ban", "red"),
        ]

        return context


class OrganizationDetailView(BaseDetailView):
    model = Organization
    template_name = 'organization/detail.html'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        org = self.get_object()

        context['active_page'] = 'organization_page'
        context['title'] = _('Organization Details')
        context['subtitle'] = _('View organization details')
        context['header_paragraph'] = _("""\
            This page shows all details of the organization, including contact info, 
            card issuance prefix, next card number, and operational settings.
        """)

        # Cards stats
        cards = org.cardaccount_set
        context['total_cards'] = cards.count()
        context['active_cards'] = cards.filter(status="active").count()
        context['overdrawn_cards'] = cards.filter(balance__lt=0).count()
        context['next_card_number'] = org.next_card_number

        # Students, Parents, Employees counts via CardAccount
        students_qs = StudentProfile.objects.filter(
            card_account__organization=org)
        employees_qs = EmployeeProfile.objects.filter(
            card_account__organization=org)
        parents_qs = ParentProfile.objects.filter(
            card_accounts__organization=org).distinct()

        context['students_count'] = students_qs.count()
        context['employees_count'] = employees_qs.count()
        context['parents_count'] = parents_qs.count()

        # Families counts
        context['families_count'] = org.family_set.count()

        # Optional: full querysets for template
        context['students'] = students_qs.select_related(
            'card_account', 'user', 'classroom')
        context['employees'] = employees_qs.select_related(
            'card_account', 'user')
        context['parents'] = parents_qs.prefetch_related(
            'card_accounts', 'families')
        context['families'] = org.family_set.prefetch_related(
            'parents', 'students')

        return context


class OrganizationCreateView(BaseModelView, CreateView):
    model = Organization
    fields = ['name', 'organization_type', 'email', 'phone_number',
              'address', 'currency', 'low_balance_threshold']
    success_url = reverse_lazy('organizations:organization-list')
    title = _("Add Organization")
    subtitle = _("Fill the form to add a new organization")
    header_paragraph = _(
        "Create a new organization and configure basic settings including card prefixes and operational parameters.")


class OrganizationUpdateView(BaseModelView, UpdateView):
    model = Organization
    fields = ['name', 'organization_type', 'email', 'phone_number',
              'address', 'currency', 'low_balance_threshold']
    success_url = reverse_lazy('organizations:organization-list')
    title = _("Edit Organization")
    subtitle = _("Edit details of an existing organization")
    header_paragraph = _(
        "Update organization information or operational settings, including card issuance parameters.")


# -------------------------------
# Family views
# -------------------------------
class FamilyListView(BaseListView):
    model = Family
    template_name = 'generic/index.html'
    partial_parent_directory = 'generic'
    context_object_name = 'objects'
    active_page = 'organization_page'
    title = _("Families")
    subtitle = _("Manage families")
    header_paragraph = _("""View and manage all families within your organization.
        Parents can be linked to students via QR codes. You can filter, search, and manage family membership.""")
    object_crud_link = "accounts:family-create"
    object_crud_via_htmx = True

    def get_queryset(self):
        queryset = super().get_queryset()
        org = getattr(self.request.user.profile, "current_organization", None)
        if org:
            queryset = queryset.filter(organization=org)
        return queryset


class FamilyDetailView(BaseDetailView):
    model = Family
    template_name = 'organization/family/detail.html'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        family = self.get_object()
        context['active_page'] = 'family_page'
        context['title'] = _('Family Details')
        context['subtitle'] = _('View family information')
        context['header_paragraph'] = _("""View the family's linked parents and students.
            You can also generate or view the QR code for parents to join the family.""")
        context['parents'] = family.parents.all()
        context['students'] = family.students.all()
        context['qr_code_base64'] = family.get_qr_code_base64()
        return context


class FamilyCreateView(BaseModelView, CreateView):
    model = Family
    fields = ['name', 'parents', 'students']
    success_url = reverse_lazy('organizations:family-list')
    title = _("Add Family")
    subtitle = _("Create a new family")
    header_paragraph = _(
        "Create a family and optionally link parents and students.")


class FamilyUpdateView(BaseModelView, UpdateView):
    model = Family
    fields = ['name', 'parents', 'students']
    success_url = reverse_lazy('organizations:family-list')
    title = _("Edit Family")
    subtitle = _("Update family details")
    header_paragraph = _(
        "Edit the family's name and manage linked parents and students.")


def merge_duplicate_families(dry_run=True):
    print("\n=== START: Merge Duplicate Families ===")
    print(f"Dry run: {dry_run}")

    families = list(
        Family.objects.prefetch_related("parents", "students").all()
    )
    print(f"Total families loaded: {len(families)}")

    parent_to_families = defaultdict(set)
    student_to_families = defaultdict(set)

    # Build maps
    for family in families:
        for p in family.parents.all():
            parent_to_families[p.id].add(family.id)
        for s in family.students.all():
            student_to_families[s.id].add(family.id)

    print(f"Unique parents mapped: {len(parent_to_families)}")
    print(f"Unique students mapped: {len(student_to_families)}")

    # Build adjacency graph
    adjacency = defaultdict(set)

    for fam_ids in parent_to_families.values():
        for f in fam_ids:
            adjacency[f].update(fam_ids)

    for fam_ids in student_to_families.values():
        for f in fam_ids:
            adjacency[f].update(fam_ids)

    print(f"Graph built with {len(adjacency)} connected nodes")

    visited = set()
    components = []

    # Find connected components
    for family in families:
        if family.id in visited:
            continue

        queue = deque([family.id])
        component = set()

        while queue:
            fid = queue.popleft()
            if fid in visited:
                continue

            visited.add(fid)
            component.add(fid)

            for neighbor in adjacency[fid]:
                if neighbor not in visited:
                    queue.append(neighbor)

        if len(component) > 1:
            components.append(component)

    print(f"Duplicate groups found: {len(components)}")

    if not components:
        print("No duplicates found. Exiting.")
        return 0

    # Merge
    merged_count = 0

    with transaction.atomic():
        for i, component in enumerate(components, start=1):
            group = [f for f in families if f.id in component]

            print(f"\n--- Group {i} ---")
            print(f"Family IDs: {[f.id for f in group]}")

            # Sort by oldest
            group.sort(key=lambda f: f.created_at)
            primary = group[0]
            duplicates = group[1:]

            print(f"Primary family: {primary.id}")
            print(f"Duplicates to merge: {[f.id for f in duplicates]}")

            for dup in duplicates:
                print(f"\nMerging family {dup.id} -> {primary.id}")

                # Parents
                for parent in dup.parents.all():
                    if not primary.parents.filter(id=parent.id).exists():
                        print(f"  + Adding parent {parent.id}")
                        if not dry_run:
                            primary.parents.add(parent)

                # Students
                for student in dup.students.all():
                    if not primary.students.filter(id=student.id).exists():
                        print(f"  + Adding student {student.id}")
                        if not dry_run:
                            primary.students.add(student)

                if not dry_run:
                    print(f"  - Deleting family {dup.id}")
                    dup.delete()
                else:
                    print(f"  (Dry run) Would delete family {dup.id}")

            merged_count += 1

    print("\n=== DONE ===")
    print(f"Groups merged: {merged_count}")

    return merged_count


def synchronize_families(request):
    organization = request.user.profile.current_organization
    created_families = 0

    print("\n=== START: Synchronize Families ===")

    students = StudentProfile.objects.filter(
        organization=organization,
        parent_email_list__isnull=False
    ).exclude(parent_email_list="")

    parents = ParentProfile.objects.filter(
        organization=organization,
        email__isnull=False
    )

    print(f"Students to process: {students.count()}")
    print(f"Available parents: {parents.count()}")

    with transaction.atomic():
        for student in students:
            print(
                f"\n--- Processing student {student.id} ({student.last_name}) ---")

            email_list = [
                e.strip().lower()
                for e in student.parent_email_list.split(",")
                if e.strip()
            ]

            print(f"Emails: {email_list}")

            if not email_list:
                print("→ No valid emails, skipping")
                continue

            matched_parents = parents.filter(email__in=email_list)

            if not matched_parents.exists():
                print("→ No matching parents found, skipping")
                continue

            print(f"Matched parents: {[p.id for p in matched_parents]}")

            # 🔹 Find families with ANY overlap (parent OR student)
            families = Family.objects.filter(
                organization=organization
            ).filter(
                Q(parents__in=matched_parents) | Q(students=student)
            ).distinct()

            print(f"Matching families found: {[f.id for f in families]}")

            family = None

            if families.exists():
                # Pick the first as primary
                family = families.first()
                print(f"→ Using existing family {family.id}")

                # 🔥 If multiple families → merge them
                if families.count() > 1:
                    print(
                        f"⚠️ Multiple families detected: {[f.id for f in families]}")

                    primary = family
                    duplicates = families.exclude(id=primary.id)

                    for dup in duplicates:
                        print(f"Merging family {dup.id} → {primary.id}")

                        # Merge parents
                        for parent in dup.parents.all():
                            if not primary.parents.filter(id=parent.id).exists():
                                print(f"  + Adding parent {parent.id}")
                                primary.parents.add(parent)

                        # Merge students
                        for s in dup.students.all():
                            if not primary.students.filter(id=s.id).exists():
                                print(f"  + Adding student {s.id}")
                                primary.students.add(s)

                        print(f"  - Deleting family {dup.id}")
                        dup.delete()

            else:
                # 🔹 Create new family
                family_name = f"Famille - {student.last_name}"[:128]
                family = Family.objects.create(
                    organization=organization,
                    name=family_name,
                )
                created_families += 1
                print(f"→ Created new family {family.id} ({family_name})")

            # 🔹 Link parents
            for parent in matched_parents:
                if not family.parents.filter(id=parent.id).exists():
                    print(f"  + Linking parent {parent.id}")
                    family.parents.add(parent)

            # 🔹 Link student
            if not family.students.filter(id=student.id).exists():
                print(f"  + Linking student {student.id}")
                family.students.add(student)

            # 🔹 Sync card accounts
            if student.card_account:
                for parent in matched_parents:
                    print(f"  + Sync card account to parent {parent.id}")
                    parent.card_accounts.add(student.card_account)

    print("\n=== DONE: Synchronize Families ===")
    print(f"Families created: {created_families}")

    messages.success(
        request,
        f"{created_families} families synchronized successfully."
    )

    return redirect(reverse("organizations:family-list"))


def create_parent_accounts(request):

    org = getattr(request.user.profile, "current_organization", None)

    if not org:
        messages.error(request, "No current organization found.")
        return redirect(request.META.get("HTTP_REFERER", "/"))

    parents = ParentProfile.objects.filter(
        organization=org,
        email__isnull=False,
    ).filter(
        account_credential__isnull=True
    )

    if not parents.exists():
        messages.info(request, "All parents already have accounts.")
        return redirect(request.META.get("HTTP_REFERER", "/"))

    total_created = 0

    with transaction.atomic():
        for parent in parents:

            # 🔥 SINGLE SOURCE OF TRUTH
            cred = create_parent_access(parent)

            if not cred:
                continue

            # PDF generation stays here (or move later if you want)
            generate_parent_invitation_pdf(
                cred.identifier,
                cred.password,
                parent
            )

            total_created += 1
            print(f"user created ---------------: {cred.user}")

    if total_created:
        messages.success(
            request,
            f"{total_created} parent accounts created successfully."
        )
    else:
        messages.info(request, "No accounts were created.")

    return redirect(request.META.get("HTTP_REFERER", "/"))


def export_parent_credentials(request):
    import logging
    logger = logging.getLogger(__name__)

    org = getattr(request.user.profile, "current_organization", None)
    if not org:
        messages.error(request, "No current organization found.")
        return redirect(request.META.get("HTTP_REFERER", "/"))

    credentials = (
        ParentAccountCredential.objects
        .filter(organization=org)
        .select_related("parent")
        .prefetch_related("parent__families__students__classroom")
    )

    logger.info(f"Export requested for {credentials.count()} credentials")

    if not credentials.exists():
        messages.info(request, "No parent credentials found.")
        return redirect(request.META.get("HTTP_REFERER", "/"))

    folder = os.path.join(settings.MEDIA_ROOT, "parent_invitations")

    # Verify folder access
    try:
        os.makedirs(folder, exist_ok=True)
        logger.info(f"Using folder: {folder}")
    except Exception as e:
        logger.error(f"Failed to create folder {folder}: {str(e)}")
        messages.error(
            request, f"Erreur: impossible de créer le dossier d'export")
        return redirect(request.META.get("HTTP_REFERER", "/"))

    # Pour les gros volumes (>50 credentials), utiliser un fichier temporaire
    # au lieu de la mémoire pour éviter les problèmes de RAM
    use_temp_file = credentials.count() > 50
    logger.info(f"Using temp file: {use_temp_file}")

    generated_pdfs = []
    processed_count = 0
    error_count = 0

    # Create ZIP file (in memory for small exports, on disk for large ones)
    temp_file = None
    try:
        if use_temp_file:
            # For large exports: use temporary file to avoid memory issues
            temp_file = tempfile.NamedTemporaryFile(
                delete=False, suffix='.zip')
            zip_target = temp_file.name
            print(f"Using temporary file for large export: {zip_target}")
        else:
            # For small exports: use memory buffer
            zip_buffer = BytesIO()
            zip_target = zip_buffer

        with zipfile.ZipFile(zip_target, "w", zipfile.ZIP_DEFLATED) as zip_file:

            for cred in credentials:
                try:
                    parent = cred.parent
                    identifier = cred.identifier
                    password = cred.password

                    # rebuild file path
                    pdf_filename = f"{identifier}_{parent.last_name}_{parent.first_name}.pdf"
                    pdf_path = os.path.join(folder, pdf_filename)

                    # If PDF doesn't exist, generate it automatically
                    if not os.path.exists(pdf_path):
                        logger.info(f"Generating missing PDF: {pdf_filename}")
                        try:
                            from organizations.services.credentials_generator import generate_parent_invitation_pdf
                            generated_path = generate_parent_invitation_pdf(
                                identifier, password, parent)

                            if os.path.exists(generated_path):
                                generated_pdfs.append(pdf_filename)
                                logger.info(f"✓ Generated: {pdf_filename}")
                                # Update path to newly generated file
                                pdf_path = generated_path
                            else:
                                logger.error(
                                    f"✗ Failed to generate: {pdf_filename}")
                                error_count += 1
                                continue

                        except Exception as gen_error:
                            logger.error(
                                f"✗ Error generating {pdf_filename}: {str(gen_error)}", exc_info=True)
                            error_count += 1
                            continue

                    # Read PDF file
                    try:
                        with open(pdf_path, "rb") as f:
                            pdf_bytes = f.read()

                        if not pdf_bytes:
                            logger.error(f"Empty PDF file: {pdf_filename}")
                            error_count += 1
                            continue

                    except Exception as read_error:
                        logger.error(
                            f"Failed to read PDF {pdf_filename}: {str(read_error)}")
                        error_count += 1
                        continue

                    classes = set()

                    # correct relationship
                    for family in parent.families.all():
                        for student in family.students.all():
                            classroom = student.classroom
                            if classroom and classroom.name:
                                classes.add(classroom.name)

                    if not classes:
                        classes = {"Unassigned"}

                    for class_name in classes:
                        safe_class_name = class_name.replace("/", "-")
                        zip_path = f"{safe_class_name}/{identifier}.pdf"

                        zip_file.writestr(zip_path, pdf_bytes)

                    processed_count += 1

                    # Log progress every 10 files
                    if processed_count % 10 == 0:
                        print(
                            f"Processed {processed_count}/{credentials.count()} credentials")

                except Exception as e:
                    error_count += 1
                    print(
                        f"Error processing credential {cred.identifier}: {str(e)}")
                    continue

        # Show user feedback
        total_credentials = credentials.count()

        if processed_count == 0:
            # No PDFs were exported at all
            # Clean up temp file if exists
            if temp_file:
                os.unlink(temp_file.name)
            messages.error(
                request,
                f"Aucun PDF n'a pu être exporté. {error_count} erreur(s) rencontrée(s)."
            )
            return redirect(request.META.get("HTTP_REFERER", "/"))

        # Build success message
        success_msg = f"Export réussi : {processed_count}/{total_credentials} credential(s) exporté(s)."

        if generated_pdfs:
            success_msg += f" {len(generated_pdfs)} PDF(s) généré(s) automatiquement."
            messages.success(request, success_msg)
        else:
            messages.success(request, success_msg)

        if error_count > 0:
            messages.warning(
                request,
                f"{error_count} erreur(s) rencontrée(s) pendant l'export."
            )

        # Return response based on export method
        if use_temp_file:
            # For large exports: use FileResponse with streaming
            temp_file.close()
            zip_size = os.path.getsize(temp_file.name)

            response = FileResponse(
                open(temp_file.name, 'rb'),
                content_type='application/zip',
                as_attachment=True,
                filename='parent_credentials.zip'
            )
            response["Content-Length"] = zip_size
            response["Accept-Ranges"] = "bytes"
            response["Cache-Control"] = "no-cache"

            # Schedule temp file deletion after response is sent
            # Note: FileResponse will close the file handle automatically
            import atexit
            atexit.register(lambda: os.path.exists(
                temp_file.name) and os.unlink(temp_file.name))

            print(f"Streaming large export: {zip_size / (1024*1024):.2f} MB")
            return response
        else:
            # For small exports: use memory buffer
            zip_size = zip_buffer.tell()  # Get size before seeking
            zip_buffer.seek(0)  # Go back to beginning to read

            response = HttpResponse(
                zip_buffer.getvalue(), content_type="application/zip")
            response["Content-Disposition"] = 'attachment; filename="parent_credentials.zip"'
            response["Content-Length"] = zip_size
            response["Accept-Ranges"] = "bytes"
            response["Cache-Control"] = "no-cache"

            print(
                f"Returning memory-based export: {zip_size / (1024*1024):.2f} MB")
            return response

    except Exception as e:
        # Clean up temp file if exists
        if temp_file and os.path.exists(temp_file.name):
            os.unlink(temp_file.name)
        print(f"Critical error during export: {str(e)}")
        messages.error(request, f"Erreur lors de l'export: {str(e)}")
        return redirect(request.META.get("HTTP_REFERER", "/"))


BATCH_SIZE = 10  # Number of classes per export


def export_parent_credentials_batch(request):
    org = getattr(request.user.profile, "current_organization", None)
    if not org:
        messages.error(request, "No current organization found.")
        return HttpResponse(status=400)

    # Initialize session info on first call
    if "export_classes" not in request.session:
        credentials = ParentAccountCredential.objects.filter(organization=org).select_related(
            "parent").prefetch_related("parent__families__students__classroom")
        class_set = set()
        for cred in credentials:
            for family in cred.parent.families.all():
                for student in family.students.all():
                    classroom = student.classroom
                    if classroom and classroom.name:
                        class_set.add(classroom.name)
        if not class_set:
            class_set = {"Unassigned"}

        request.session["export_classes"] = sorted(class_set)
        request.session["export_index"] = 0

    all_classes = request.session["export_classes"]
    start_idx = request.session["export_index"]
    end_idx = min(start_idx + BATCH_SIZE, len(all_classes))
    batch_classes = all_classes[start_idx:end_idx]

    # Update session for next batch
    request.session["export_index"] = end_idx

    # Filter credentials for these classes
    credentials = ParentAccountCredential.objects.filter(organization=org).select_related(
        "parent").prefetch_related("parent__families__students__classroom")

    # Build ZIP in memory
    zip_buffer = BytesIO()
    folder = os.path.join(settings.MEDIA_ROOT, "parent_invitations")
    os.makedirs(folder, exist_ok=True)

    with zipfile.ZipFile(zip_buffer, "w", zipfile.ZIP_DEFLATED) as zip_file:
        for cred in credentials:
            parent_classes = set()
            for family in cred.parent.families.all():
                for student in family.students.all():
                    classroom = student.classroom
                    if classroom and classroom.name:
                        parent_classes.add(classroom.name)
            if not parent_classes:
                parent_classes = {"Unassigned"}

            # Only export if parent belongs to this batch
            if not parent_classes.intersection(batch_classes):
                continue

            # PDF generation same as before
            identifier = cred.identifier
            password = cred.password
            pdf_filename = f"{identifier}_{cred.parent.last_name}_{cred.parent.first_name}.pdf"
            pdf_path = os.path.join(folder, pdf_filename)

            if not os.path.exists(pdf_path):
                from organizations.services.credentials_generator import generate_parent_invitation_pdf
                generate_parent_invitation_pdf(
                    identifier, password, cred.parent)

            with open(pdf_path, "rb") as f:
                pdf_bytes = f.read()

            for class_name in parent_classes:
                if class_name in batch_classes:
                    safe_class_name = class_name.replace("/", "-")
                    zip_path = f"{safe_class_name}/{identifier}.pdf"
                    zip_file.writestr(zip_path, pdf_bytes)

    zip_buffer.seek(0)
    response = HttpResponse(zip_buffer, content_type="application/zip")
    response["Content-Disposition"] = f'attachment; filename="parent_credentials_batch_{start_idx+1}_{end_idx}.zip"'
    response["Content-Length"] = zip_buffer.tell()
    response["Cache-Control"] = "no-cache"
    return response


# -------------------------------
# ParentProfile views
# -------------------------------
class ParentProfileListView(BaseListView):
    model = ParentProfile
    template_name = 'generic/index.html'
    partial_parent_directory = 'generic'
    context_object_name = 'objects'
    active_page = 'parents_page'
    title = _("Parents")
    subtitle = _("Manage parent profiles")
    header_paragraph = _(
        "View and manage parents. You can link them to student card accounts and families.")
    object_crud_link = "accounts:parentprofile-create"
    object_crud_via_htmx = True

    def get_queryset(self):
        queryset = super().get_queryset()
        org = getattr(self.request.user.profile, "current_organization", None)
        # if org:
        #     queryset = queryset.filter(
        #         card_accounts__organization=org).distinct()
        return queryset


class ParentProfileDetailView(BaseDetailView):
    model = ParentProfile
    template_name = 'organization/parent/detail.html'
    context_object_name = 'parent'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        parent = self.get_object()
        context['active_page'] = 'parents_page'
        context['title'] = _('Parent Details')
        context['subtitle'] = _('View parent information')
        context['header_paragraph'] = _(
            """View linked card accounts, families, and other details for this parent.""")
        context['card_accounts'] = parent.card_accounts.all()
        context['families'] = parent.families.all()
        return context


class ParentProfileCreateView(BaseModelView, CreateView):
    model = ParentProfile
    fields = ['first_name', 'last_name', 'gender',
              'email', 'phone_number', 'card_accounts']
    success_url = reverse_lazy('accounts:parentprofile-list')
    title = _("Add Parent")
    subtitle = _("Create a new parent profile")
    header_paragraph = _(
        "Create a parent profile and optionally link card accounts.")


class ParentProfileUpdateView(BaseModelView, UpdateView):
    model = ParentProfile
    fields = ['first_name', 'last_name', 'gender',
              'email', 'phone_number', 'card_accounts']
    success_url = reverse_lazy('accounts:parentprofile-list')
    title = _("Edit Parent")
    subtitle = _("Update parent details")
    header_paragraph = _(
        "Edit parent information and manage linked card accounts.")


# -------------------------------
# StudentProfile views
# -------------------------------
class StudentProfileListView(BaseListView):
    model = StudentProfile
    template_name = 'generic/index.html'
    partial_parent_directory = 'generic'
    context_object_name = 'objects'
    active_page = 'students_page'
    title = _("Students")
    subtitle = _("Manage student profiles")
    header_paragraph = _(
        "View and manage students, their card accounts, education level, and class information.")
    object_crud_link = "accounts:studentprofile-create"
    object_crud_via_htmx = True

    def get_queryset(self):
        queryset = super().get_queryset()
        bulk_generate_card_for_profile(queryset)
        return queryset

    def get_display_fields(self):
        """Override to customize which fields to display based on user role"""
        # Check if user is a parent
        user = self.request.user
        from accounts.models import UserOrganizationRole
        is_parent = False
        try:
            current_org = getattr(user.profile, "current_organization", None)
            if current_org:
                user_role = user.organization_roles.filter(
                    organization=current_org).first()
                if user_role and user_role.role == UserOrganizationRole.Role.PARENT:
                    is_parent = True
        except Exception:
            pass

        if is_parent:
            # For parents: hide student_id and other sensitive fields
            return [
                {"name": "first_name", "verbose": _(
                    "First Name"), "type": "text"},
                {"name": "last_name", "verbose": _(
                    "Last Name"), "type": "text"},
                {"name": "classroom", "verbose": _("Classroom"), "type": "fk"},
                {"name": "gender", "verbose": _("Gender"), "type": "text"},
            ]
        else:
            # For staff/admin: show all fields including student_id
            return super().get_display_fields()


class StudentProfileDetailView(BaseDetailView):
    model = StudentProfile
    template_name = 'organization/student/detail.html'
    context_object_name = 'student'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        student = self.get_object()
        context['active_page'] = 'students_page'
        context['title'] = _('Student Details')
        context['subtitle'] = _('View student information')
        context['header_paragraph'] = _(
            "View student card account, education level, class, and parent contacts.")
        context['card_account'] = student.card_account
        return context


class StudentProfileCreateView(BaseModelView, CreateView):
    model = StudentProfile
    fields = ['last_name', 'first_name', 'gender', 'classroom',
              'parent_email_list']
    success_url = reverse_lazy('accounts:studentprofile-list')
    title = _("Add Student")
    subtitle = _("Create a new student profile")
    header_paragraph = _(
        "Create a student profile and link it to a card account.")


class StudentProfileUpdateView(BaseModelView, UpdateView):
    model = StudentProfile
    fields = ['last_name', 'first_name', 'gender', 'classroom',
              'parent_email_list']
    success_url = reverse_lazy('accounts:studentprofile-list')
    title = _("Edit Student")
    subtitle = _("Update student details")
    header_paragraph = _(
        "Edit student information and manage card account linkage.")


# -------------------------------
# Classroom views
# -------------------------------
class ClassroomListView(BaseListView):
    model = Classroom
    template_name = 'generic/index.html'
    partial_parent_directory = 'generic'
    context_object_name = 'objects'
    active_page = 'organization_page'
    title = _("Classrooms")
    subtitle = _("Manage classrooms")
    header_paragraph = _(""" 
        View and manage all classrooms in the system. You can filter, search, and sort classrooms 
        by name, education level, and status.
    """)
    object_crud_link = "organizations:classroom-create"
    object_crud_via_htmx = False

    def get_queryset(self):
        queryset = super().get_queryset()

        # Optional filters
        name = self.request.GET.get("name")
        education_level = self.request.GET.get("education_level")
        is_graduation_class = self.request.GET.get("is_graduation_class")

        if name:
            queryset = queryset.filter(name__icontains=name)
        if education_level:
            queryset = queryset.filter(education_level=education_level)
        if is_graduation_class in ["true", "false"]:
            queryset = queryset.filter(
                is_graduation_class=(is_graduation_class == "true"))

        return queryset

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        queryset = self.get_queryset()

        # Define custom icons and colors for each education level
        level_styles = {
            "preschool": {"icon": "fa-solid fa-baby", "color": "pink"},
            "primary": {"icon": "fa-solid fa-hands-holding-child", "color": "green"},
            "middle": {"icon": "fa-solid fa-child-reaching", "color": "orange"},
            "high": {"icon": "fa-solid fa-user-graduate", "color": "blue"},
        }

        education_levels_summary = []
        for level_value, level_label in Classroom.EducationLevel.choices:
            count = queryset.filter(education_level=level_value).count()
            style = level_styles.get(
                level_value, {"icon": "fa-solid fa-chalkboard", "color": "gray"})
            education_levels_summary.append(
                (level_label, count, style["icon"], style["color"])
            )

        context['education_levels'] = list(Classroom.EducationLevel.choices)
        context['data_groups'] = education_levels_summary

        return context


class ClassroomDetailView(BaseDetailView):
    model = Classroom
    template_name = 'organization/classroom/detail.html'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        classroom = self.get_object()

        context['active_page'] = 'organization_page'
        context['title'] = _('Classroom Details')
        context['subtitle'] = _('View classroom details')
        context['header_paragraph'] = _(""" 
            This page shows all details of the classroom, including education level, description, 
            notes, and number of students.
        """)

        # Optional: quick stats
        context['total_students'] = classroom.student_profiles.count()
        context['is_graduation_class'] = classroom.is_graduation_class

        return context


class ClassroomCreateView(BaseModelView, CreateView):
    model = Classroom
    fields = ['education_level', 'name', 'description',
              'note', 'is_graduation_class']
    success_url = reverse_lazy('organizations:classroom-list')
    title = _("Add Classroom")
    subtitle = _("Fill the form to add a new classroom")
    header_paragraph = _(
        "Create a new classroom and configure its details including education level, description, "
        "notes, and whether it is a graduation class."
    )


class ClassroomUpdateView(BaseModelView, UpdateView):
    model = Classroom
    fields = ['education_level', 'name', 'description',
              'note', 'is_graduation_class']
    success_url = reverse_lazy('organizations:classroom-list')
    title = _("Edit Classroom")
    subtitle = _("Edit details of an existing classroom")
    header_paragraph = _(
        "Update classroom information or operational settings, including education level and "
        "graduation class status."
    )


# -------------------------------
# EmployeeProfile views
# -------------------------------
class EmployeeProfileListView(BaseListView):
    model = EmployeeProfile
    template_name = 'generic/index.html'
    partial_parent_directory = 'generic'
    context_object_name = 'objects'
    active_page = 'employees_page'
    title = _("Employees")
    subtitle = _("Manage employee profiles")
    header_paragraph = _(
        "View and manage employee card accounts, IDs, and department information.")
    object_crud_link = "accounts:employeeprofile-create"
    object_crud_via_htmx = True

    def get_queryset(self):
        queryset = super().get_queryset()
        bulk_generate_card_for_profile(queryset)
        return queryset


class EmployeeProfileDetailView(BaseDetailView):
    model = EmployeeProfile
    template_name = 'organization/employee/detail.html'
    context_object_name = 'employee'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        employee = self.get_object()
        context['active_page'] = 'employees_page'
        context['title'] = _('Employee Details')
        context['subtitle'] = _('View employee information')
        context['header_paragraph'] = _(
            "View employee card account, ID, and department information.")
        context['card_account'] = employee.card_account
        return context


class EmployeeProfileCreateView(BaseModelView, CreateView):
    model = EmployeeProfile
    fields = ['last_name', 'first_name', 'department']
    success_url = reverse_lazy('accounts:employeeprofile-list')
    title = _("Add Employee")
    subtitle = _("Create a new employee profile")
    header_paragraph = _(
        "Create an employee profile and link it to a card account.")


class EmployeeProfileUpdateView(BaseModelView, UpdateView):
    model = EmployeeProfile
    fields = ['last_name', 'first_name', 'department']
    success_url = reverse_lazy('accounts:employeeprofile-list')
    title = _("Edit Employee")
    subtitle = _("Update employee details")
    header_paragraph = _(
        "Edit employee information and manage card account linkage.")


def get_departments(organization):
    return (
        EmployeeProfile.objects
        .filter(organization=organization)
        .values_list("department", flat=True)
        .distinct()
    )


# -------------------------------
# ParentAccountCredential views
# -------------------------------
class ParentAccountCredentialListView(BaseListView):
    model = ParentAccountCredential
    template_name = 'generic/index.html'
    partial_parent_directory = 'generic'
    context_object_name = 'objects'
    active_page = 'organization_page'
    title = _("Parent Credentials")
    subtitle = _("Manage generated parent login credentials")
    header_paragraph = _(
        "View and manage generated credentials for parents."
    )

    def get_queryset(self):
        queryset = super().get_queryset()
        org = getattr(self.request.user.profile, "current_organization", None)
        if org:
            queryset = queryset.filter(organization=org)
        return queryset

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['is_actionable'] = True
        context['model_detail_url'] = None
        context['object_crud_link'] = None
        return context


class ParentAccountCredentialDetailView(BaseDetailView):
    model = ParentAccountCredential
    template_name = 'organization/parent_credential/detail.html'
    context_object_name = 'credential'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        credential = self.get_object()

        context['active_page'] = 'organization_page'
        context['title'] = _('Credential Details')
        context['subtitle'] = _('View parent login credential')
        context['header_paragraph'] = _(
            "View login identifier, password, and export status."
        )

        context['parent'] = credential.parent
        context['user'] = credential.user
        context['organization'] = credential.organization

        return context


class ParentAccountCredentialCreateView(BaseModelView, CreateView):
    model = ParentAccountCredential
    fields = ['parent', 'user', 'organization', 'identifier', 'password']
    success_url = reverse_lazy('accounts:parentcredential-list')

    title = _("Generate Credential")
    subtitle = _("Create login credentials for a parent")
    header_paragraph = _(
        "Generate a login identifier and password for a parent."
    )

    def form_valid(self, form):
        # Optional: auto-fill organization from current user
        org = getattr(self.request.user.profile, "current_organization", None)
        if org:
            form.instance.organization = org
        return super().form_valid(form)


class ParentAccountCredentialUpdateView(BaseModelView, UpdateView):
    model = ParentAccountCredential
    fields = ['identifier', 'password']
    success_url = reverse_lazy('accounts:parentcredential-list')

    title = _("Edit Credential")
    subtitle = _("Update login credential")
    header_paragraph = _(
        "Modify identifier or password."
    )


@require_POST
def reset_user_password_view(request, identifier):
    if not identifier:
        return HttpResponseBadRequest("Missing identifier")

    entity_type = request.POST.get("entity_type")

    # Parse regenerate: default False, True only if explicitly "true"/"1"/"yes"
    regenerate_raw = request.POST.get("regenerate", "").lower().strip()
    regenerate = regenerate_raw in ("true", "1", "yes", "on")

    try:
        if entity_type == "parent":
            reset_parent_password(identifier, regenerate=regenerate)

        elif entity_type == "employee":
            reset_employee_password(identifier, regenerate=regenerate)

        elif entity_type == "student":
            reset_student_password(identifier, regenerate=regenerate)

        else:
            return HttpResponseBadRequest("Invalid entity type")

        messages.success(request, _("Password reset successfully."))

    except Exception as e:
        messages.error(request, f"Failed to reset password: {str(e)}")

    return redirect(request.META.get("HTTP_REFERER", "/"))


# -------------------------------
# StudentAccountCredential views
# -------------------------------
class StudentAccountCredentialListView(BaseListView):
    model = StudentAccountCredential
    template_name = 'generic/index.html'
    partial_parent_directory = 'generic'
    context_object_name = 'objects'
    active_page = 'organization_page'
    title = _("Student Credentials")
    subtitle = _("Manage generated student login credentials")
    header_paragraph = _(
        "View and manage generated credentials for students."
    )
    object_crud_link = "accounts:studentcredential-create"
    object_crud_via_htmx = True

    def get_queryset(self):
        queryset = super().get_queryset()
        org = getattr(self.request.user.profile, "current_organization", None)
        if org:
            queryset = queryset.filter(organization=org)
        return queryset


class StudentAccountCredentialDetailView(BaseDetailView):
    model = StudentAccountCredential
    template_name = 'organization/student_credential/detail.html'
    context_object_name = 'credential'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        credential = self.get_object()

        context['active_page'] = 'organization_page'
        context['title'] = _('Credential Details')
        context['subtitle'] = _('View student login credential')
        context['header_paragraph'] = _(
            "View login identifier, password, and export status."
        )

        context['student'] = credential.student
        context['user'] = credential.user
        context['organization'] = credential.organization

        return context


class StudentAccountCredentialCreateView(BaseModelView, CreateView):
    model = StudentAccountCredential
    fields = ['student', 'user', 'organization', 'identifier', 'password']
    success_url = reverse_lazy('accounts:studentcredential-list')

    title = _("Generate Credential")
    subtitle = _("Create login credentials for a student")
    header_paragraph = _(
        "Generate a login identifier and password for a student."
    )

    def form_valid(self, form):
        org = getattr(self.request.user.profile, "current_organization", None)
        if org:
            form.instance.organization = org
        return super().form_valid(form)


class StudentAccountCredentialUpdateView(BaseModelView, UpdateView):
    model = StudentAccountCredential
    fields = ['identifier', 'password']
    success_url = reverse_lazy('accounts:studentcredential-list')

    title = _("Edit Credential")
    subtitle = _("Update login credential")
    header_paragraph = _(
        "Modify identifier or password."
    )


# -------------------------------
# EmployeeAccountCredential views
# -------------------------------
class EmployeeAccountCredentialListView(BaseListView):
    model = EmployeeAccountCredential
    template_name = 'generic/index.html'
    partial_parent_directory = 'generic'
    context_object_name = 'objects'
    active_page = 'organization_page'
    title = _("Employee Credentials")
    subtitle = _("Manage generated employee login credentials")
    header_paragraph = _(
        "View and manage generated credentials for employees."
    )
    object_crud_link = "accounts:employeecredential-create"
    object_crud_via_htmx = True

    def get_queryset(self):
        queryset = super().get_queryset()
        org = getattr(self.request.user.profile, "current_organization", None)
        if org:
            queryset = queryset.filter(organization=org)
        return queryset


class EmployeeAccountCredentialDetailView(BaseDetailView):
    model = EmployeeAccountCredential
    template_name = 'organization/employee_credential/detail.html'
    context_object_name = 'credential'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        credential = self.get_object()

        context['active_page'] = 'organization_page'
        context['title'] = _('Credential Details')
        context['subtitle'] = _('View employee login credential')
        context['header_paragraph'] = _(
            "View login identifier, password, and export status."
        )

        context['employee'] = credential.employee
        context['user'] = credential.user
        context['organization'] = credential.organization

        return context


class EmployeeAccountCredentialCreateView(BaseModelView, CreateView):
    model = EmployeeAccountCredential
    fields = ['employee', 'user', 'organization', 'identifier', 'password']
    success_url = reverse_lazy('accounts:employeecredential-list')

    title = _("Generate Credential")
    subtitle = _("Create login credentials for an employee")
    header_paragraph = _(
        "Generate a login identifier and password for an employee."
    )

    def form_valid(self, form):
        org = getattr(self.request.user.profile, "current_organization", None)
        if org:
            form.instance.organization = org
        return super().form_valid(form)


class EmployeeAccountCredentialUpdateView(BaseModelView, UpdateView):
    model = EmployeeAccountCredential
    fields = ['identifier', 'password']
    success_url = reverse_lazy('accounts:employeecredential-list')

    title = _("Edit Credential")
    subtitle = _("Update login credential")
    header_paragraph = _(
        "Modify identifier or password."
    )


@login_required(login_url='accounts:login')
def export_finances(request):
    if not (request.user.is_superuser or request.user.is_platform_admin):
        return HttpResponseForbidden()
    if request.method != "POST":
        return redirect("base:home")

    date = request.POST.get("date")
    email = request.POST.get("email")

    if not email:
        messages.error(request, "Email is required.")
        return redirect("base:home")

    parsed_date = parse_date(date) if date else None

    try:
        zip_paths, base_dir = export_finances_as_zip(parsed_date)

        # Format time nicely
        now = timezone.localtime()
        formatted_time = now.strftime("%d/%m/%Y à %H:%M")

        # Your message
        message = f"""
            Export des données

            Bonjour,

            Veuillez trouver en pièce jointe l’export des données.

            Généré à : {formatted_time}

            Cordialement,
            Votre système
        """

        # Send email
        mail = EmailMessage(
            subject="Export des données",
            body=message,
            from_email=settings.DEFAULT_FROM_EMAIL,
            to=[email],
        )

        # Attach ZIP files
        for path in zip_paths:
            mail.attach_file(path)

        mail.send()

        messages.success(request, f"Export envoyé à {email}")

    except Exception as e:
        messages.error(request, f"Export échoué : {str(e)}")

    return redirect("organizations:organization-dashboard")
