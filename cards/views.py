# -------------------------
# Standard library
# -------------------------
import openpyxl
from django.db import transaction as db_transaction
from django.http import FileResponse
from django.utils.timezone import localtime, make_aware, now
from django.utils.timezone import make_aware
from django.utils.timezone import now
from django.contrib.admin.views.decorators import staff_member_required
from concurrent.futures import ThreadPoolExecutor
import os
import io
import csv
import json
import uuid
import base64
import hashlib
import zipfile
import urllib.request
import urllib.error
from datetime import datetime, timedelta
from decimal import Decimal
from urllib.parse import urlencode, quote
from base.services.data_export_cron import export_and_email_data
from base.utils import current_month, db_retry
# -------------------------
# Third-party
# -------------------------
import jwt
import hmac
import requests
from decouple import config
# -------------------------
# Django core
# -------------------------
from django.conf import settings
from django.db import models, transaction, IntegrityError
from django.db.models import (
    Sum, Count, Avg, Q, Max, DecimalField
)
from django.db.models.functions import Coalesce, TruncDate, TruncHour
from django.shortcuts import render, redirect, get_object_or_404
from django.http import JsonResponse, HttpResponse
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.views.decorators.http import require_POST
from django.views.decorators.csrf import csrf_exempt
from django.views import View
from django.views.generic import CreateView, UpdateView, DetailView
from django.urls import reverse_lazy
from django.utils import timezone
from django.utils.translation import gettext_lazy as _
from django.utils.dateparse import parse_datetime
from django.core.files import File
from django.core.files.base import ContentFile
from django.core.cache import cache
from django.utils.decorators import method_decorator
from django import forms
# -------------------------
# Local apps
# -------------------------
from cards.models import (
    CardAccount, CardDebit, CardPurchase,
    CardRecharge, CardSnapshot, CardTransaction,
    RechargeReference
)
from cards.services.card_file_generator import generate_card_pdf
from cards.services.card_file_exporter import export_cards_as_zip
from cards.shell import ensure_card_file, export_card_purchases_by_card, export_recharges_by_card, generate_card_for_profile, generate_cards_for_qr_version, normalize_cards_balances, normalize_cards_balances_via_transactions, rotate_qr_for_reprintable_cards
from cards.utils import FEDAPAY_STATUS_MAP, check_recharge, is_allowed_run_time, rotate_qr_and_regenerate_file_for_reprintable_cards, verify_fedapay_txn
from organizations.models import (
    EmployeeProfile, Organization,
    ParentProfile, StudentProfile
)
from base.views import BaseListView, BaseDetailView, BaseModelView
from base.mixins import AdminFilteringMixin, TabBuilderMixin
import logging

from stores.models import Sale
logger = logging.getLogger(__name__)


@login_required(login_url='accounts:login')
def cards_dashboard(request):
    header_paragraph = _(
        """
        Welcome to the cards dashboard, where you can monitor and manage all aspects of the school's card system in one place.
        From tracking card balances and recent transactions to managing recharges and cardholder accounts, this dashboard
        provides a clear overview to help you make informed decisions and keep daily operations running smoothly.
        """
    )

    metrics = CardAccount.objects.aggregate(
        total_cards=Count("id"),
        active_cards=Count("id", filter=Q(status="active")),
        total_balance=Coalesce(Sum("balance"), 0),
    )
    total_recharges = CardRecharge.objects.count()
    total_transactions = CardTransaction.objects.count()

    context = {
        "active_page": "card_page",
        "model_icon": "fa-solid fa-credit-card",
        "header_paragraph": header_paragraph,
        "title": _("Cards dashboard"),
        "subtitle": _("Overview of the school's card system"),
        "total_cards": metrics["total_cards"],
        "active_cards": metrics["active_cards"],
        "total_recharges": total_recharges,
        "total_transactions": total_transactions,
        "total_balance": metrics["total_balance"],
    }

    return render(request, 'cards/dashboard.html', context)


@login_required(login_url='accounts:login')
def cards_analytics(request):
    now = timezone.now()
    start_of_day = now.replace(hour=0, minute=0, second=0, microsecond=0)
    start_of_week = start_of_day - \
        timezone.timedelta(days=start_of_day.weekday())
    start_of_month = now.replace(
        day=1, hour=0, minute=0, second=0, microsecond=0)

    # ============================
    # CARD STATUS BREAKDOWN
    # ============================
    card_status_qs = CardAccount.objects.values(
        "status").annotate(count=Count("id"))
    # Convert to dict for easy template access
    card_status_stats = {
        "active": next((c["count"] for c in card_status_qs if c["status"] == "active"), 0),
        "unassigned": next((c["count"] for c in card_status_qs if c["status"] == "unassigned"), 0),
        "deactivated": next((c["count"] for c in card_status_qs if c["status"] == "deactivated"), 0),
    }

    # ============================
    # BALANCE STATISTICS
    # ============================
    balance_stats = CardAccount.objects.aggregate(
        total=Sum("balance"),
        average=Avg("balance"),
        max=Sum("balance"),  # optional if needed
        min=Sum("balance"),
    )

    # ============================
    # RECHARGE STATISTICS
    # ============================
    recharge_stats = CardRecharge.objects.aggregate(
        total_recharges=Count("id"),
        total_amount=Sum("amount"),
        average_amount=Avg("amount"),
    )

    today_recharges = CardRecharge.objects.filter(
        created_at__gte=start_of_day
    ).aggregate(
        count=Count("id"),
        amount=Sum("amount")
    )

    weekly_recharges = CardRecharge.objects.filter(
        created_at__gte=start_of_week
    ).aggregate(
        count=Count("id"),
        amount=Sum("amount")
    )

    monthly_recharges = CardRecharge.objects.filter(
        created_at__gte=start_of_month
    ).aggregate(
        count=Count("id"),
        amount=Sum("amount")
    )

    # ============================
    # PURCHASE STATISTICS
    # ============================
    purchase_stats = CardPurchase.objects.aggregate(
        # Count the total number of card purchases
        total_purchases=Count("id"),
        # Sum the total_amount from related Sale
        total_amount=Sum("sale__total_amount"),
        # Average the total_amount from related Sale
        average_amount=Avg("sale__total_amount"),
    )

    today_purchases = CardPurchase.objects.filter(
        created_at__gte=start_of_day
    ).aggregate(
        count=Count("id"),
        amount=Sum("sale__total_amount")
    )

    weekly_purchases = CardPurchase.objects.filter(
        created_at__gte=start_of_week
    ).aggregate(
        count=Count("id"),
        amount=Sum("sale__total_amount")
    )

    monthly_purchases = CardPurchase.objects.filter(
        created_at__gte=start_of_month
    ).aggregate(
        count=Count("id"),
        amount=Sum("sale__total_amount")
    )

    # ============================
    # TRANSACTION STATISTICS
    # ============================

    # 31 days ago
    start_date = timezone.now().date() - timedelta(days=30)
    end_date = timezone.now().date()

    # Initialize a list of dates
    date_list = [start_date + timedelta(days=i) for i in range(31)]

    # Initialize dicts for each type
    credits = {d: 0 for d in date_list}
    debits = {d: 0 for d in date_list}

    # Query transactions in last 31 days
    transactions = CardTransaction.objects.filter(
        created_at__date__gte=start_date,
        created_at__date__lte=end_date
    ).values('created_at__date', 'transaction_type').annotate(
        total_amount=Sum('amount')
    )

    # Fill in the dicts
    for t in transactions:
        date = t['created_at__date']
        if t['transaction_type'] == 'credit':
            credits[date] = t['total_amount'] or 0
        else:
            debits[date] = t['total_amount'] or 0

    # Send to template
    transaction_dates = [d.strftime('%Y-%m-%d') for d in date_list]
    credit_amounts = [credits[d] for d in date_list]
    debit_amounts = [debits[d] for d in date_list]

    # ============================
    # TOP CARDHOLDERS
    # ============================

    top_cardholders = CardAccount.objects.order_by("-balance")[:10]

    top_cardholders_aggregate = sum(
        (c.balance for c in top_cardholders),
        Decimal("0.00")
    )

    top_cardholders_average = (
        top_cardholders_aggregate / Decimal(len(top_cardholders))
        if top_cardholders
        else Decimal("0.00")
    )

    # ============================
    # TOP PURCHASERS
    # ============================

    top_purchasers = list(
        CardAccount.objects.annotate(
            total_purchase=Coalesce(
                Sum("sales__total_amount", output_field=DecimalField()),
                Decimal("0.00"),
                output_field=DecimalField(),
            )
        )
        .order_by("-total_purchase")
        .values("holder_first_name", "holder_last_name", "total_purchase")[:10]
    )

    top_purchasers_aggregate = sum(
        (c["total_purchase"] for c in top_purchasers),
        Decimal("0.00")
    )

    top_purchasers_average = (
        top_purchasers_aggregate / Decimal(len(top_purchasers))
        if top_purchasers
        else Decimal("0.00")
    )
    # ============================
    # CONTEXT
    # ============================
    context = {
        "active_page": "card_page",
        "model_icon": "fa-solid fa-chart-pie",
        "title": _("Cards Analytics"),
        "subtitle": _("Detailed insights into card usage and balances"),

        "card_status_stats": card_status_stats,
        "balance_stats": balance_stats,

        "recharge_stats": recharge_stats,
        "today_recharges": today_recharges,
        "weekly_recharges": weekly_recharges,
        "monthly_recharges": monthly_recharges,

        "purchase_stats": purchase_stats,
        "today_purchases": today_purchases,
        "weekly_purchases": weekly_purchases,
        "monthly_purchases": monthly_purchases,

        "transaction_dates": transaction_dates,
        "credit_amounts": credit_amounts,
        "debit_amounts": debit_amounts,

        "top_cardholders": top_cardholders,
        "top_cardholders_average": top_cardholders_average,
        "top_cardholders_agreggate": top_cardholders_aggregate,

        "top_purchasers": top_purchasers,
        "top_purchasers_average": top_purchasers_average,
        "top_purchasers_agreggate": top_purchasers_aggregate,
    }

    if not request.user.is_platform_admin:
        context["active_page"] = "card_stats_page"

    return render(request, "cards/analytics.html", context)


def export_organization_cards(request, organization_id):
    cards = CardAccount.objects.filter(
        organization_id=organization_id,
        status__in=["active", "unassigned"]
    )

    zip_file = export_cards_as_zip(
        cards,
        zip_name=f"organization_{organization_id}_cards.zip"
    )

    response = HttpResponse(
        zip_file,
        content_type="application/zip"
    )
    response["Content-Disposition"] = f'attachment; filename="{zip_file.name}"'

    return response


# Generic Scanner -------------------------------
class GenericQRScanView(View):
    template_name = "generic/qr_scanner.html"

    def get(self, request):
        qr_data = request.GET.get("qr")
        next_view = request.GET.get("next")
        object_type = request.GET.get("type")
        error = None

        if qr_data and next_view and object_type:
            try:
                object_pk = int(qr_data.split(":")[0])

                if object_type == "card_account":
                    obj = get_object_or_404(CardAccount, pk=object_pk)

                    if request.GET.get("require_balance") == "true" and obj.balance <= 0:
                        error = _("Insufficient balance.")

                else:
                    error = _("Unsupported QR type.")

                if not error:
                    return redirect(f"{next_view}?current_card_account={obj.pk}")

            except Exception:
                error = _("Invalid QR code.")

        return render(request, self.template_name, {"error": error})


# -------------------------------
# CardAccount views
# -------------------------------
class CardAccountListView(BaseListView):
    model = CardAccount
    template_name = 'generic/index.html'
    partial_parent_directory = 'generic'
    context_object_name = 'objects'
    active_page = 'card_page'
    title = _("Card Accounts")
    subtitle = _("Manage card accounts")
    header_paragraph = _("""
        View and manage all card accounts for your organization. 
        You can filter, sort, and search card accounts by status, card number, and holder type. 
        Administrators can activate, deactivate, or update cardholder details, ensuring secure management of all cards.""")
    object_crud_link = "cards:card-account-create"
    object_crud_via_htmx = True

    def get_queryset(self):
        queryset = super().get_queryset()
        user = self.request.user
        # Apply filters
        card_number = self.request.GET.get("card_number")
        status = self.request.GET.get("status")
        holder_type = self.request.GET.get("holder_type")

        if card_number:
            queryset = queryset.filter(card_number__icontains=card_number)

        if status:
            queryset = queryset.filter(status=status)

        if holder_type:
            queryset = queryset.filter(holder_type=holder_type)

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
            # For parents: hide sensitive fields like ID, user, qr_hash
            return [
                {"name": "card_number", "verbose": _(
                    "Card Number"), "type": "text"},
                {"name": "holder_first_name", "verbose": _(
                    "First Name"), "type": "text"},
                {"name": "holder_last_name", "verbose": _(
                    "Last Name"), "type": "text"},
                {"name": "balance", "verbose": _("Balance"), "type": "text"},
                {"name": "status", "verbose": _("Status"), "type": "text"},
            ]
        else:
            # For staff/admin: show all fields
            return super().get_display_fields()

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        queryset = self.get_queryset()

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

        # All choices
        context['statuses'] = list(CardAccount.Status.choices)
        context['holder_types'] = list(CardAccount.HolderType.choices)

        # Data groups for dashboard - hide for parents
        if not is_parent:
            context['data_groups'] = [
                (_("Active Cards"), queryset.filter(status="active").count(),
                 "fa-solid fa-check-circle", "green"),
                (_("Reprintable Cards"), queryset.filter(status="reprint").count(),
                 "fa-solid fa-circle-question", "purple"),
                (_("Deactivated Cards"), queryset.filter(is_active=False).count(),
                 "fa-solid fa-ban", "red"),
                (_("Overdrawn  Cards"), queryset.filter(balance__lt=0).count(),
                 "fa-solid fa-exclamation-triangle", "orange"),  # adjusted icon/color
            ]

        # Highlight page for non-admin users
        if not self.request.user.is_staff and getattr(self.request.user, "role", None) not in ['admin', 'super_admin']:
            context["active_page"] = "card_account_page"

        return context


class CardAccountDetailView(TabBuilderMixin, AdminFilteringMixin, BaseDetailView):
    model = CardAccount
    template_name = 'card_account/detail.html'
    context_object_name = 'card_account'
    active_page = 'card_page'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        user = self.request.user

        total_recharged = self.object.recharges.filter(
            status="completed").aggregate(total=Sum("amount"))["total"] or 0
        total_spent = self.object.sales.aggregate(total=Sum("total_amount"))[
            "total"] or Decimal("0.00")

        print('total_recharged : ', total_recharged)
        print('total_spent : ', total_spent)
        print('expected balance : ', total_recharged - total_spent)

        context['total_recharged'] = total_recharged
        context['total_spent'] = total_spent

        context['title'] = _('Card Account Details')
        context['subtitle'] = _('View card account details')
        context['header_paragraph'] = _("""
            This page provides detailed information about a card account, 
            including card number, holder details, status, and balance. 
            Administrators can view or manage the QR code, activate/deactivate cards, 
            and ensure that card accounts are correctly assigned and secure.""")

        if not self.request.user.is_platform_admin:
            context["active_page"] = "card_account_page"

        # --------------------------
        # Tabs
        # --------------------------
        context["tabs"] = [
            self.build_tab(
                CardRecharge,
                id="recharges_tab",
                title="Card Recharges",
                icon=CardRecharge.model_icon,
                model_container="card-recharge-list",
                model_create_url=None,
                show_add=False,
                model_list_url="cards:card-recharge-list",
                url_query_string=f"?origin=partial&card_account_id={self.object.id}",
            ),
            self.build_tab(
                CardPurchase,
                id="purchases_tab",
                title="Card Purchases",
                icon=CardPurchase.model_icon,
                model_create_url=None,
                show_add=False,
                model_container="card-purchase-list",
                model_list_url="cards:card-purchase-list",
                url_query_string=f"?origin=partial&card_account_id={self.object.id}",
            ),
        ]

        return context


class CardAccountCreateView(BaseModelView, CreateView):
    model = CardAccount
    fields = [
        'holder_type', 'holder_first_name', 'holder_last_name',
        'holder_phone_number', 'status',  # , 'user'
    ]
    success_url = reverse_lazy('cards:card-account-list')
    title = _("Add Card Account")
    subtitle = _("Fill the form to add a new card account")
    header_paragraph = _(
        "Create a new card account for a cardholder in your organization."
    )

    # -----------------------------
    # Pre-fill organization & card_number
    # -----------------------------
    def get_initial(self):
        initial = super().get_initial()
        org = getattr(self.request.user.profile, "current_organization", None)
        if org:
            initial["organization"] = org
            initial["card_number"] = f"{org.card_prefix}{org.next_card_number:05d}"
        return initial

    # -----------------------------
    # Hide fields if org exists
    # -----------------------------
    def get_form(self, form_class=None):
        form = super().get_form(form_class)
        # Optionally, hide or disable form fields based on the org
        org = getattr(self.request.user.profile, "current_organization", None)
        return form

    # -----------------------------
    # Server-side enforcement
    # -----------------------------
    def form_valid(self, form):
        org = getattr(self.request.user.profile, "current_organization", None)
        if org:
            # Enforce server-side values for hidden fields
            form.instance.organization = org
            form.instance.card_number = f"{org.card_prefix}{org.next_card_number:05d}"

            # Set the holder type automatically based on organization type
            if org.organization_type == 'school':
                form.instance.holder_type = 'student'
            else:
                form.instance.holder_type = 'employee'

        # Save the form inside a transaction to ensure atomicity
        with transaction.atomic():
            response = super().form_valid(form)

            # Increment org card counter safely
            if form.instance.organization:
                org = form.instance.organization
                org.next_card_number += 1  # Increment the next card number
                # Save the updated org
                org.save(update_fields=["next_card_number"])

        return response

    # -----------------------------
    # Return detailed form errors
    # -----------------------------
    def form_invalid(self, form):
        error_dict = form.errors.get_json_data()
        print("Form validation errors:", json.dumps(error_dict, indent=2))
        return HttpResponse(
            json.dumps({"success": False, "errors": error_dict}),
            content_type="application/json",
            status=400
        )


class CardAccountUpdateView(BaseModelView, UpdateView):
    model = CardAccount
    fields = [
        'holder_type', 'holder_first_name', 'holder_last_name',
        'holder_phone_number',  'status', 'qr_hash', 'qr_version', 'balance'
    ]
    success_url = reverse_lazy('cards:card-account-list')
    title = _("Edit Card Account")
    subtitle = _("Edit details of an existing card account")
    header_paragraph = _(
        "Update cardholder information, change status, or assign the card to a user.")


class ExportCardDataView(View):

    def get(self, request, pk):
        card = CardAccount._base_manager.filter(id=pk).first()
        # ✅ Generate CSV files (bytes)
        recharges_csv = export_recharges_by_card(pk)
        purchases_csv = export_card_purchases_by_card(pk)

        # ✅ Create ZIP in memory
        zip_buffer = io.BytesIO()

        with zipfile.ZipFile(zip_buffer, "w", zipfile.ZIP_DEFLATED) as zf:
            zf.writestr("recharges.csv", recharges_csv)
            zf.writestr("achats.csv", purchases_csv)

        zip_buffer.seek(0)

        # ✅ Response
        response = HttpResponse(
            zip_buffer.getvalue(),
            content_type="application/zip"
        )
        response["Content-Disposition"] = (
            f'attachment; filename="card_{card.card_number}_export.zip"'
        )

        return response


@method_decorator(login_required, name='dispatch')
class RotateCardQRView(View):
    """
    Rotate the QR for a CardAccount and redirect to the referrer
    with a success or error message.
    """

    def post(self, request, pk, *args, **kwargs):
        card = get_object_or_404(
            CardAccount, pk=pk, organization=request.user.profile.current_organization)

        try:
            card.rotate_qr()
            messages.success(
                request, _(f"QR code for card {card.formatted_card_number} rotated successfully."))
        except Exception as e:
            messages.error(request, _(f"Failed to rotate QR: {str(e)}"))

        # Redirect back to the referring page, fallback to homepage
        return redirect(request.META.get('HTTP_REFERER', '/'))


@login_required
def rotate_cards_qr(request):
    """
    Rotate the QR codes for multiple CardAccounts selected via POST.
    Expects 'card_ids' as a list of IDs.
    Redirects back to the referrer with success/error messages.
    """
    if request.method != "POST":
        messages.error(request, _("Invalid request method."))
        return redirect(request.META.get('HTTP_REFERER', '/'))

    card_ids = request.POST.getlist('card_ids')
    if not card_ids:
        messages.error(request, _("No cards selected for QR rotation."))
        return redirect(request.META.get('HTTP_REFERER', '/'))

    current_org = request.user.profile.current_organization
    cards = CardAccount.objects.filter(
        pk__in=card_ids, organization=current_org)

    if not cards.exists():
        messages.error(request, _(
            "Selected cards not found in your organization."))
        return redirect(request.META.get('HTTP_REFERER', '/'))

    success_cards = []
    failed_cards = []

    for card in cards:
        try:
            card.rotate_qr()
            success_cards.append(card.formatted_card_number)
        except Exception as e:
            failed_cards.append((card.formatted_card_number, str(e)))

    if success_cards:
        messages.success(
            request,
            _(f"QR codes rotated successfully for cards: {', '.join(success_cards)}")
        )
    if failed_cards:
        error_messages = ", ".join(
            [f"{num} ({err})" for num, err in failed_cards])
        messages.error(request, _(
            f"Failed to rotate QR for cards: {error_messages}"))

    return redirect(request.META.get('HTTP_REFERER', '/'))


@login_required(login_url='accounts:login')
def card_accounts(request):
    """
    List of card accounts accessible by the parent or cardholder.
    """
    user = request.user

    # Determine role
    parent_profile = getattr(user, 'parent_profile', None)
    student_profile = getattr(user, 'student_profile', None)
    employee_profile = getattr(user, 'employee_profile', None)

    if parent_profile:
        card_accounts = parent_profile.card_accounts.all()
    elif student_profile:
        card_accounts = CardAccount.objects.filter(
            id=student_profile.card_account.id
        )
    elif employee_profile:
        card_accounts = CardAccount.objects.filter(
            id=employee_profile.card_account.id
        )
    elif user.is_staff:
        card_accounts = CardAccount.objects.all()
    else:
        card_accounts = CardAccount.objects.none()

    card_accounts = card_accounts.order_by('created_at')

    # ----------------------
    # 📊 STATISTICS
    # ----------------------

    total_cards = card_accounts.count()

    total_balance = card_accounts.aggregate(
        total=Sum('balance')
    )['total'] or 0

    # Overdrawn cards (negative balance)
    overdrawn_cards = card_accounts.filter(balance__lt=0)
    overdrawn_count = overdrawn_cards.count()

    # ----------------------
    # 🧾 RECENT ACTIVITY
    # ----------------------

    recent_purchases = CardPurchase.objects.filter(
        sale__card_account__in=card_accounts
    ).select_related(
        'sale', 'sale__store', 'sale__card_account'
    ).prefetch_related(
        'items__sale_item__product_stock__product'
    ).order_by('-created_at')

    recent_recharges = CardRecharge.objects.filter(
        card_account__in=card_accounts
    ).select_related('card_account').order_by('-created_at')

    # ✅ Apply filter only if not None
    first_login = user.first_login
    if first_login:
        recent_purchases = recent_purchases.filter(
            created_at__gte=first_login)[:5]
        recent_recharges = recent_recharges.filter(
            created_at__gte=first_login)[:5]

    # ----------------------
    # CONTEXT
    # ----------------------

    context = {
        "active_page": "card_account_page",
        "model_icon": "fa-solid fa-id-card",
        "title": _("Card Accounts"),
        "subtitle": _("List of accessible accounts"),
        "header_paragraph": _("View the card accounts you can manage."),
        "card_accounts": card_accounts,

        # Stats
        "total_cards": total_cards,
        "total_balance": total_balance,
        "overdrawn_cards": overdrawn_cards,
        "overdrawn_count": overdrawn_count,

        # Activity
        "recent_purchases": recent_purchases,
        "recent_recharges": recent_recharges,
    }

    return render(request, 'cards/card_accounts.html', context)


@login_required(login_url='accounts:login')
def card_account_detail(request, pk):
    """
    Display detailed information and full activity (recharges + purchases)
    for a specific child's card account.
    Only accessible by the parent of that child.
    """
    user = request.user

    # Ensure the user has a parent profile
    try:
        parent_profile = user.parent_profile
    except AttributeError:
        messages.error(request, _("You do not have a parent profile."))
        return redirect("base:home")

    # Retrieve the card account
    card_account = get_object_or_404(CardAccount, id=pk)

    # Get all children linked to this parent
    families = parent_profile.families.all()
    students = StudentProfile.objects.filter(families__in=families).distinct()
    student_ids = students.values_list('id', flat=True)

    # Permission check
    if not card_account.student or card_account.student.id not in student_ids:
        messages.error(request, _(
            "You do not have permission to view this card account."))
        return redirect("organizations:parent-dashboard")

    # ✅ Purchases
    purchases = CardPurchase.objects.filter(
        sale__card_account=card_account
    ).select_related(
        'sale', 'sale__store'
    ).prefetch_related(
        'items__sale_item__product_stock__product'
    ).order_by('-created_at')

    # ✅ Recharges (adjust model name if different)
    recharges = CardRecharge.objects.filter(
        card_account=card_account, status="completed"
    ).select_related(
        'card_account'
    ).order_by('-created_at')

    # ✅ Apply filter only if not None
    first_login = user.first_login
    if first_login:
        purchases = purchases.filter(created_at__gte=first_login)
        recharges = recharges.filter(created_at__gte=first_login)

    context = {
        "active_page": "card_account_page",
        "model_icon": "fa-solid fa-credit-card",
        "title": _("Card Account Details"),
        "subtitle": f"{_('Card Number')} : {card_account.card_number}",
        "header_paragraph": _("Full activity history for this card."),

        # data
        "card_account": card_account,
        "purchases": purchases,
        "recharges": recharges,
    }

    return render(request, "cards/card_account_detail.html", context)


@login_required(login_url='accounts:login')
def my_card_account(request):
    user = request.user

    card_account = None

    # Try student profile
    if hasattr(user, "student_profile") and user.student_profile.card_account:
        card_account = user.student_profile.card_account

    # Try employee profile if no student card
    elif hasattr(user, "employee_profile") and user.employee_profile.card_account:
        card_account = user.employee_profile.card_account

    # If no card found → show message page
    if not card_account:
        return render(request, "cards/no_card.html", {
            "title": _("No Card Account"),
            "message": _("You have no attributed card."),
        })

    # ✅ Purchases
    purchases = CardPurchase.objects.filter(
        sale__card_account=card_account
    ).select_related(
        'sale', 'sale__store'
    ).prefetch_related(
        'items__sale_item__product_stock__product'
    ).order_by('-created_at')

    # ✅ Recharges
    recharges = CardRecharge.objects.filter(
        card_account=card_account,
        status="completed"
    ).select_related(
        'card_account'
    ).order_by('-created_at')

    # ✅ Optional filtering
    if user.first_login:
        purchases = purchases.filter(created_at__gte=user.first_login)
        recharges = recharges.filter(created_at__gte=user.first_login)

    context = {
        "active_page": "card_account_page",
        "model_icon": "fa-solid fa-credit-card",
        "title": _("My Card Account"),
        "subtitle": f"{_('Card Number')} : {card_account.card_number}",
        "header_paragraph": _("Full activity history for this card."),
        "card_account": card_account,
        "purchases": purchases,
        "recharges": recharges,
    }

    return render(request, "cards/card_account_detail.html", context)


@login_required(login_url='accounts:login')
def card_account_analytics(request, pk):
    card = get_object_or_404(CardAccount, pk=pk)
    now = timezone.now()
    today = now.date()

    # CORE TOTALS
    total_recharged = card.recharges.filter(
        status="completed").aggregate(total=Sum("amount"))["total"] or 0
    total_spent = card.sales.aggregate(total=Sum("total_amount"))[
        "total"] or Decimal("0.00")
    balance = total_recharged - total_spent

    # HELPER: Daily Data
    def get_daily(days):
        start_date = today - timedelta(days=days - 1)
        recharge_qs = card.recharges.filter(status="completed", created_at__date__gte=start_date)\
            .annotate(day=TruncDate("created_at"))\
            .values("day").annotate(total=Sum("amount"))
        purchase_qs = card.sales.filter(created_at__date__gte=start_date)\
            .annotate(day=TruncDate("created_at"))\
            .values("day").annotate(total=Sum("total_amount"))

        recharge_map = {r["day"]: float(r["total"]) for r in recharge_qs}
        purchase_map = {p["day"]: float(p["total"]) for p in purchase_qs}

        labels, recharges, purchases = [], [], []
        for i in range(days):
            day = start_date + timedelta(days=i)
            labels.append(day.strftime("%Y-%m-%d"))
            recharges.append(recharge_map.get(day, 0))
            purchases.append(purchase_map.get(day, 0))
        return {"labels": labels, "recharges": recharges, "purchases": purchases}

    # HELPER: Hourly Last 24h
    def get_hourly_24h():
        start_time = now - timedelta(hours=23)
        recharge_qs = card.recharges.filter(status="completed", created_at__gte=start_time)\
            .annotate(hour=TruncHour("created_at"))\
            .values("hour").annotate(total=Sum("amount"))
        purchase_qs = card.sales.filter(created_at__gte=start_time)\
            .annotate(hour=TruncHour("created_at"))\
            .values("hour").annotate(total=Sum("total_amount"))

        recharge_map = {r["hour"]: float(r["total"]) for r in recharge_qs}
        purchase_map = {p["hour"]: float(p["total"]) for p in purchase_qs}

        labels, recharges, purchases = [], [], []
        for i in range(24):
            hour = start_time + timedelta(hours=i)
            truncated = hour.replace(minute=0, second=0, microsecond=0)
            labels.append(hour.strftime("%H:00"))
            recharges.append(recharge_map.get(truncated, 0))
            purchases.append(purchase_map.get(truncated, 0))
        return {"labels": labels, "recharges": recharges, "purchases": purchases}

    last_24_hours = get_hourly_24h()
    last_7_days = get_daily(7)
    last_30_days = get_daily(30)

    # EXTRA ANALYTICS
    avg_daily_recharge_7d = sum(last_7_days["recharges"]) / 7
    avg_daily_spent_7d = sum(last_7_days["purchases"]) / 7
    net_flow_7d = [r - p for r,
                   p in zip(last_7_days["recharges"], last_7_days["purchases"])]
    peak_hour_index = last_24_hours["purchases"].index(
        max(last_24_hours["purchases"])) if last_24_hours["purchases"] else None
    peak_hour_label = last_24_hours["labels"][peak_hour_index] if peak_hour_index is not None else None

    context = {
        "card": card,
        "total_recharged": total_recharged,
        "total_spent": total_spent,
        "balance": balance,
        "last_24_hours": last_24_hours,
        "last_7_days": last_7_days,
        "last_30_days": last_30_days,
        "avg_daily_recharge_7d": avg_daily_recharge_7d,
        "avg_daily_spent_7d": avg_daily_spent_7d,
        "net_flow_7d": net_flow_7d,
        "peak_hour_label": peak_hour_label,
    }

    return render(request, "card_account/_analytics.html", context)


@login_required(login_url='accounts:login')
def generate_profile_card_accounts(request):
    """
    Bulk generates CardAccounts for a given organization, optionally filtered
    by holder_type. Uses generate_card_for_profile to ensure safe serials and
    proper file/QR handling.
    """
    org = getattr(request.user.profile, "current_organization", None)
    if not org:
        messages.error(request, "No current organization found.")
        return redirect(request.META.get("HTTP_REFERER", "/"))

    type_param = request.GET.get("holder_type", "all").lower()

    model_map = {
        "student": (StudentProfile, CardAccount.HolderType.STUDENT),
        "employee": (EmployeeProfile, CardAccount.HolderType.EMPLOYEE),
    }

    if type_param == "all":
        models_to_process = model_map.values()
    elif type_param in model_map:
        models_to_process = [model_map[type_param]]
    else:
        messages.error(request, "Invalid holder type.")
        return redirect(request.META.get("HTTP_REFERER", "/"))

    total_created = 0

    for model, holder_type in models_to_process:
        # Only process profiles without a card
        profiles = model.objects.filter(organization=org)
        for profile in profiles:
            if profile.card_account:
                # Skip profiles that already have a card
                continue

            card = generate_card_for_profile(profile)
            if card:
                total_created += 1

    # Messages
    if total_created:
        messages.success(
            request, f"{total_created} cards created successfully.")
    else:
        messages.info(request, "No new cards were created.")

    return redirect(request.META.get("HTTP_REFERER", "/"))


@login_required(login_url='accounts:login')
def regenerate_card_files(request):
    org = getattr(request.user.profile, "current_organization", None)

    if not org:
        messages.error(request, "No current organization found.")
        return redirect(request.META.get("HTTP_REFERER", "/"))

    cards = CardAccount.objects.filter(organization=org)

    stats = {
        "linked": 0,
        "generated": 0,
        "skipped": 0,
        "error": 0,
    }

    for card in cards:
        result = ensure_card_file(card)

        if result in stats:
            stats[result] += 1

    if stats["generated"]:
        messages.success(request, f"{stats['generated']} files generated.")
    if stats["linked"]:
        messages.success(request, f"{stats['linked']} files linked.")
    if stats["skipped"]:
        messages.info(request, f"{stats['skipped']} already up-to-date.")
    if stats["error"]:
        messages.error(request, f"{stats['error']} failed.")

    return redirect(request.META.get("HTTP_REFERER", "/"))


@login_required(login_url='accounts:login')
def regenerate_card_file(request, pk):
    card = get_object_or_404(CardAccount, pk=pk)

    result = ensure_card_file(card, force_regenerate=True)

    if result == "generated":
        messages.success(request, f"Card regenerated for {card.card_number}")
    elif result == "linked":
        messages.success(request, f"Card linked for {card.card_number}")
    elif result == "skipped":
        messages.info(request, f"Card already up-to-date")
    else:
        messages.error(request, f"Failed for {card.card_number}")

    return redirect(request.META.get("HTTP_REFERER", "/"))


@login_required(login_url='accounts:login')
def export_overdrawn_cards(request):

    cards = CardAccount.objects.filter(balance__lt=0)

    # If no cards → show info message
    if not cards.exists():
        messages.info(request, _(
            "There are no overdrawn card accounts to export."))
        return redirect(request.META.get("HTTP_REFERER", "/"))

    response = HttpResponse(content_type="text/csv")
    response["Content-Disposition"] = 'attachment; filename="overdrawn_cards.csv"'

    writer = csv.writer(response)

    writer.writerow([
        _("Card Number"),
        _("Holder Name"),
        _("Phone"),
        _("Holder Type"),
        _("Balance"),
        _("Status"),
        _("Organization"),
    ])

    for card in cards:
        writer.writerow([
            card.card_number,
            card.full_name,
            card.holder_phone_number,
            card.holder_type,
            card.balance,
            card.status,
            card.organization
        ])

    # Success message
    messages.success(
        request,
        _("Overdrawn cards exported successfully.")
    )

    return response


@login_required(login_url='accounts:login')
def export_student_cards(request):

    cards = CardAccount.objects.filter(
        holder_type=CardAccount.HolderType.STUDENT
    ).select_related(
        "student",
        "student__classroom"
    )

    if not cards.exists():
        messages.info(request, _(
            "There are no student card accounts to export."))
        return redirect(request.META.get("HTTP_REFERER", "/"))

    response = HttpResponse(content_type="text/csv")
    response["Content-Disposition"] = 'attachment; filename="student_cards.csv"'

    writer = csv.writer(response)

    writer.writerow([
        _("Card Number"),
        _("Student Name"),
        _("Phone"),
        _("Classroom"),
        _("Balance"),
        _("Status"),
        _("Organization"),
    ])

    for card in cards:
        student = getattr(card, "student", None)

        student_name = ""
        classroom = ""
        phone = ""

        if student:
            student_name = f"{student.last_name} {student.first_name}"
            phone = student.phone_number
            classroom = str(student.classroom) if student.classroom else ""

        writer.writerow([
            card.card_number,
            student_name,
            phone,
            classroom,
            card.balance,
            card.status,
            card.organization,
        ])

    messages.success(request, _("Student cards exported successfully."))

    return response


@staff_member_required
def rotate_and_export_reprintable_cards_view(request):

    # rotate qr + regenerate PDFs
    cards = rotate_qr_and_regenerate_file_for_reprintable_cards()

    if not cards:
        messages.info(request, "No cards available for export.")
        return redirect(request.META.get("HTTP_REFERER", "/admin/"))

    zip_buffer = io.BytesIO()

    with zipfile.ZipFile(zip_buffer, "w", zipfile.ZIP_DEFLATED) as zip_file:

        for card in cards:

            if not card.card_file:
                continue

            try:
                card.card_file.open("rb")
                zip_file.writestr(
                    f"card_{card.card_number}_v{card.qr_version}.pdf",
                    card.card_file.read()
                )
                card.card_file.close()

            except Exception as e:
                print(f"Export failed for card {card.id}: {e}")

    zip_buffer.seek(0)

    return FileResponse(
        zip_buffer,
        as_attachment=True,
        filename="reprintable_cards.zip",
        content_type="application/zip"
    )


@staff_member_required
def export_rotated_cards_view(request):
    """
    Export already-generated PDFs for cards rotated
    within a date range.

    Query params:
    ?start_date=2026-05-01
    &end_date=2026-05-10

    If no dates are provided, exports today's rotated cards.
    """

    start_date = request.GET.get("start_date")
    end_date = request.GET.get("end_date")

    try:

        # Default to today if no dates provided
        if not start_date and not end_date:

            today = localtime(now()).date()

            start = make_aware(
                datetime.combine(today, datetime.min.time())
            )

            end = start + timedelta(days=1)

            start_date = today.strftime("%Y-%m-%d")
            end_date = start_date

        # Require both if one is provided
        elif not start_date or not end_date:

            messages.error(
                request,
                "Please provide both start date and end date."
            )

            return redirect(
                request.META.get("HTTP_REFERER", "/")
            )

        else:

            start = make_aware(
                datetime.strptime(start_date, "%Y-%m-%d")
            )

            end = make_aware(
                datetime.strptime(end_date, "%Y-%m-%d")
            ) + timedelta(days=1)

    except ValueError:

        messages.error(
            request,
            "Invalid date format. Please use YYYY-MM-DD."
        )

        return redirect(
            request.META.get("HTTP_REFERER", "/")
        )

    cards = CardAccount.objects.filter(
        qr_rotated_at__gte=start,
        qr_rotated_at__lt=end
    ).exclude(card_file="")

    if not cards.exists():

        messages.info(
            request,
            f"No rotated cards found between "
            f"{start_date} and {end_date}."
        )

        return redirect(
            request.META.get("HTTP_REFERER", "/")
        )

    zip_buffer = io.BytesIO()

    exported_count = 0

    with zipfile.ZipFile(
        zip_buffer,
        "w",
        zipfile.ZIP_DEFLATED
    ) as zip_file:

        for card in cards:

            if not card.card_file:
                continue

            try:
                card.card_file.open("rb")

                filename = (
                    f"card_{card.card_number}"
                    f"_v{card.qr_version}.pdf"
                )

                zip_file.writestr(
                    filename,
                    card.card_file.read()
                )

                exported_count += 1

            except Exception as e:
                print(
                    f"Failed exporting "
                    f"card_{card.card_number}_v{card.qr_version}: {e}"
                )

    if exported_count == 0:

        messages.warning(
            request,
            "No valid card PDFs were available for export."
        )

        return redirect(
            request.META.get("HTTP_REFERER", "/")
        )

    zip_buffer.seek(0)

    response = HttpResponse(
        zip_buffer.getvalue(),
        content_type="application/zip"
    )

    response["Content-Disposition"] = (
        f'attachment; filename="rotated_cards_{start_date}_to_{end_date}.zip"'
    )

    return response


# -----------------------------
# CardRecharge views
# -----------------------------
class CardRechargeListView(BaseListView):
    model = CardRecharge
    template_name = 'generic/index.html'
    partial_parent_directory = 'generic'
    context_object_name = 'objects'
    active_page = 'card_page'
    object_crud_link = "cards:card-recharge-create"
    object_crud_via_htmx = True
    title = _("Card Recharges")
    subtitle = _("View all card recharge records")
    header_paragraph = _("""
        Track all card recharge transactions, whether cash or mobile.
        See the party responsible, the initiator, and the transaction status
        to maintain accurate records for reporting and auditing.
    """)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)

        if not self.request.user.is_platform_admin:
            context["active_page"] = "card_recharge_page"

        return context


class CardRechargeDetailView(BaseDetailView):
    model = CardRecharge
    template_name = 'card_recharge/detail.html'
    context_object_name = 'card_recharge'
    active_page = 'card_page'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['title'] = _('Card Recharge Details')
        context['subtitle'] = _(
            'View detailed information for this card recharge')

        if not self.request.user.is_platform_admin:
            context["active_page"] = "card_recharge_page"

        return context


class CardRechargeCreateView(BaseModelView, CreateView):
    model = CardRecharge
    fields = ['card_account', 'payment_method', 'amount', 'created_at']
    success_url = reverse_lazy('cards:card-recharge-list')
    title = _("Add Card Recharge")
    subtitle = _("Fill in the information to record a new recharge")

    # -----------------------------
    # Pre-fill card_account if passed in GET
    # -----------------------------
    def get_initial(self):
        initial = super().get_initial()
        card_account_id = self.request.GET.get('card_account')
        if card_account_id:
            initial['card_account'] = card_account_id
        return initial

    # -----------------------------
    # Hide card_account field if pre-filled
    # -----------------------------
    def get_form(self, form_class=None):
        form = super().get_form(form_class)
        card_account_id = self.request.GET.get('card_account')
        if card_account_id:
            # Hide the field and clear label
            form.fields['card_account'].widget = forms.HiddenInput()
            form.fields['card_account'].label = ""
        return form

    # -----------------------------
    # Enforce server-side values for hidden fields
    # -----------------------------
    def form_valid(self, form):
        card_account_id = self.request.GET.get('card_account')
        if card_account_id:
            # Ensure the hidden card_account cannot be tampered
            form.instance.card_account_id = card_account_id

        form.instance.created_by = self.request.user
        return super().form_valid(form)

    # -----------------------------
    # Return detailed form errors as JSON
    # -----------------------------
    def form_invalid(self, form):
        error_dict = form.errors.get_json_data()
        return HttpResponse(
            json.dumps({"success": False, "errors": error_dict}),
            content_type="application/json",
            status=400
        )


class CardRechargeUpdateView(BaseModelView, UpdateView):
    model = CardRecharge
    fields = ['payment_method', 'amount', 'created_at']
    success_url = reverse_lazy('cards:card-recharge-list')
    title = _("Edit Card Recharge")
    subtitle = _("Update the recharge information")


@login_required(login_url='accounts:login')
def card_recharges(request):
    user = request.user
    current_profile = None
    card_account = None  # Default

    # Determine the user's profile
    parent_profile = getattr(user, 'parent_profile', None)
    student_profile = getattr(user, 'student_profile', None)
    employee_profile = getattr(user, 'employee_profile', None)

    # Filter recharges based on role
    if parent_profile:
        current_profile = "parent"
        card_accounts = parent_profile.card_accounts.all()
        recharges = CardRecharge.objects.filter(
            card_account__in=card_accounts,
            status='completed'
        )
    elif student_profile:
        current_profile = "cardholder"
        card_account = student_profile.card_account
        recharges = CardRecharge.objects.filter(
            card_account=card_account,
            status='completed'
        )
    elif employee_profile:
        current_profile = "cardholder"
        card_account = employee_profile.card_account
        recharges = CardRecharge.objects.filter(
            card_account=card_account,
            status='completed'
        )
    elif user.is_staff:
        current_profile = "staff"
        recharges = CardRecharge.objects.all()
    else:
        recharges = CardRecharge.objects.none()

    # Apply ordering
    recharges = recharges.order_by('-created_at')

    # Apply first-login filter if available
    first_login = getattr(user, 'first_login', None)
    if first_login:
        recharges = recharges.filter(created_at__gte=first_login)

    # Build context
    context = {
        "active_page": "card_recharge_page",
        "model_icon": "fa-solid fa-credit-card",
        "title": _("Card Recharges"),
        "subtitle": _("Recharge History"),
        "header_paragraph": _("View card recharges for the accessible card accounts."),
        "recharges": recharges,
        "current_profile": current_profile,
    }

    # Add card_account if present
    if card_account:
        context["card_account"] = card_account

    # Render templates based on role
    template = 'cards/my_card_recharges.html' if current_profile == 'cardholder' else 'cards/card_recharges.html'

    return render(request, template, context)


@login_required(login_url="accounts:login")
def card_recharge_analytics(request):
    total_recharges = CardRecharge.objects.count()

    completed_recharges = CardRecharge.objects.filter(
        status="completed"
    )

    total_amount = completed_recharges.aggregate(
        total=models.Sum("amount")
    )["total"] or 0

    by_method = (
        completed_recharges.values("payment_method")
        .annotate(total=models.Sum("amount"))
    )

    context = {
        "active_page": "card_page",
        "model_icon": "fa-solid fa-circle-dollar-to-slot",
        "title": _("Card recharge Analytics"),
        "header_paragraph": _(
            "Track card funding activity and recharge methods."
        ),
        "total_recharges": total_recharges,
        "total_amount": total_amount,
        "by_method": by_method,
    }

    if not request.user.is_platform_admin:
        context["active_page"] = "recharge_stats_page"

    return render(request, "card_recharge/analytics.html", context)


@login_required(login_url='accounts:login')
def recharge_as_parent(request):
    """
    Page for parents: displays the list of children to select which card to recharge
    """
    user = request.user

    # Check that the user is a parent
    from accounts.models import UserOrganizationRole
    is_parent = False
    try:
        current_org = getattr(user.profile, "current_organization", None)
        if current_org:
            user_role = user.organization_roles.filter(
                organization=current_org
            ).first()
            if user_role and user_role.role == UserOrganizationRole.Role.PARENT:
                is_parent = True
    except Exception:
        pass

    if not is_parent:
        messages.error(request, _("Unauthorized access"))
        return redirect('cards:card-recharge-list')

    # Get the parent's children
    from organizations.models import ParentProfile, StudentProfile
    try:
        parent_profile = user.parent_profile
        families = parent_profile.families.all()
        children = StudentProfile.objects.filter(
            families__in=families
        ).distinct()
        children_ids = list(children.values_list('id', flat=True))

        card_accounts = CardAccount.objects.filter(
            student__id__in=children_ids
        ).select_related('student').order_by("holder_last_name")
    except Exception:
        card_accounts = CardAccount.objects.none()

    context = {
        "model_icon": CardRecharge.model_icon,
        "active_page": "card_recharge_page",
        "title": _("Recharge a Card"),
        "subtitle": _("Select the child whose card you want to recharge"),
        "header_paragraph": _(
            "Choose the child whose card you want to recharge. "
            "You will then be redirected to the payment page."
        ),
        "card_accounts": card_accounts,
    }

    return render(request, "card_recharge/recharge_as_parent.html", context)


@login_required(login_url='login')
def point_of_recharge(request):
    """
    Display recharge page (GET) and process recharge (POST).
    """

    # -----------------------
    # HANDLE POST (CREATE RECHARGE)
    # -----------------------
    if request.method == "POST":

        card_id = request.POST.get("card_account_id")
        amount = request.POST.get("amount")
        payment_method = request.POST.get("payment_method")
        operator = request.POST.get("payment_operator")
        phone = request.POST.get("payment_phone")

        if not card_id or not amount:
            messages.error(request, _("Missing required fields"))
            return redirect(request.META.get("HTTP_REFERER", "/"))

        try:
            card_account = get_object_or_404(CardAccount, pk=card_id)
            amount = int(amount)

            with transaction.atomic():
                recharge = CardRecharge.objects.create(
                    card_account=card_account,
                    amount=amount,
                    payment_method=payment_method,
                    payment_operator=operator if payment_method == "mobile" else None,
                    payment_phone_number=phone if payment_method == "mobile" else None,
                    created_by=request.user
                )

                # Créditer la carte pour les paiements CASH (qui sont instantanément completed)
                if payment_method == "cash":
                    card_account = CardAccount.objects.select_for_update().get(pk=card_id)
                    card_account.balance += amount
                    card_account.save(update_fields=["balance"])
                    print(
                        f"[point_of_recharge] Card {card_account.card_number} credited with {amount} FCFA")

            messages.success(request, _("Recharge successful"))
            return redirect(request.META.get("HTTP_REFERER", "/"))

        except ValueError:
            messages.error(request, _("Invalid amount"))
            return redirect(request.META.get("HTTP_REFERER", "/"))

        except Exception:
            messages.error(request, _("Something went wrong"))
            return redirect(request.META.get("HTTP_REFERER", "/"))

    # -----------------------
    # HANDLE GET (SHOW PAGE)
    # -----------------------

    current_card_account = None
    card_account_id = request.GET.get("current_card_account")

    if card_account_id:
        current_card_account = get_object_or_404(
            CardAccount, pk=card_account_id
        )

    header_paragraph = _(
        "This page allows you to recharge customer cards quickly and "
        "securely. Select a card account, choose a recharge amount or "
        "enter a custom value, and confirm the transaction while keeping "
        "account balances automatically updated."
    )
    title = _("Card Recharge")
    subtitle = _("Recharge customer cards quickly")

    # Get organization
    current_org = getattr(request.user.profile, "current_organization", None) if hasattr(
        request.user, "profile") else None

    card_accounts = CardAccount.objects.all()

    context = {
        "model_icon": CardRecharge.model_icon,
        "active_page": "cards_page",
        "title": title,
        "subtitle": subtitle,
        "header_paragraph": header_paragraph,
        "card_accounts": card_accounts,
        "current_card_account": current_card_account,
        "recharge_presets": [100, 200, 250, 500, 1000, 1500, 2000, 2500, 3000, 5000, 10000, 20000],
        "organization": current_org,
    }

    if not request.user.is_platform_admin:
        context["active_page"] = "recharge_point_page"

    # Use different template for parents
    return render(request, "card_recharge/point_of_recharge.html", context)


# ---Mobile Payment Initializer---
def _initiate_mobile_recharge(
    *,
    card_account,
    amount,
    phone,
    network,
    created_by,
    operator_name,
    reference_generator,
    request_callable,
):
    amount = int(amount)
    if amount < 1:
        raise ValueError("Amount must be at least 1.")
    if not card_account.organization:
        raise ValueError("Card account has no organization.")

    with transaction.atomic():
        org = Organization.objects.select_for_update().get(
            pk=card_account.organization.pk
        )
        identifier = reference_generator(org)
        response_payload = request_callable(
            amount=amount,
            phone=str(phone).strip(),
            reference=identifier,
            network=network,
            organization=org,
            created_by=created_by,
            card_account=card_account,
        )
        org.next_card_recharge_number += 1
        org.save(update_fields=["next_card_recharge_number"])
        recharge_kwargs = {
            "card_account": card_account,
            "amount": amount,
            "payment_method": CardRecharge.PaymentMethod.MOBILE,
            "payment_operator": operator_name,
            "payment_phone_number": str(phone).strip(),
            "reference": response_payload.get("tx_reference")
            or response_payload.get("reference"),
            "status": response_payload.get("status", "pending"),
            "payment_datetime": timezone.now(),
        }
        if created_by is not None:
            recharge_kwargs["created_by"] = created_by
        recharge = CardRecharge.objects.create(**recharge_kwargs)
        RechargeReference.objects.create(
            reference=identifier, card_recharge=recharge)
    return {
        "message": response_payload.get("message", "Transaction initiated successfully"),
        "status": recharge.status,
        "identifier": identifier,
        "tx_reference": recharge.reference,
        # FedaPay checkout URL
        "checkout_url": response_payload.get("checkout_url"),
        "bill_url": response_payload.get("bill_url"),   # add this
        "code": response_payload.get("code"),            # add this
        "provider_payload": response_payload,
    }


# -------------------------------
# FedaPay Configuration
# -------------------------------
# FEDAPAY_SECRET = config("FEDAPAY_SECRET")
FEDAPAY_API_KEY = config("FEDAPAY_API_KEY")
FEDAPAY_ENVIRONMENT = config("FEDAPAY_ENVIRONMENT", default="sandbox")
FEDAPAY_PUBLIC_KEY = config("FEDAPAY_PUBLIC_KEY")
FEDAPAY_WEBHOOK_SECRET = config("FEDAPAY_WEBHOOK_SECRET")
FEDAPAY_API_URL = "https://api.fedapay.com/v1" if FEDAPAY_ENVIRONMENT == "live" else "https://sandbox-api.fedapay.com/v1"


# -------------------------------
# FedaPay Recharge Functions
# -------------------------------
def create_fedapay_recharge_for_api(card_account, amount, payment_method="mtn", callback_url=None, created_by=None):
    """
    Create a FedaPay transaction for card recharge

    Args:
        card_account: CardAccount instance
        amount: Recharge amount
        payment_method: Payment method FedaPay mode ('mtn', 'moov', etc.)
        callback_url: Optional callback URL (if None, uses default SITE_URL)
        created_by: User who initiated the transaction
    """
    def _reference(org):
        now = timezone.now()
        return f"{org.card_prefix}_MM_{now:%y%m%d%H%M%S}_{org.next_card_recharge_number:04d}"

    def _request(**kwargs):
        """Make API call to FedaPay to create a transaction"""

        headers = {
            "Authorization": f"Bearer {FEDAPAY_API_KEY}",
            "Content-Type": "application/json",
            "Accept": "application/json",
        }

        created_by_user = kwargs.get("created_by")
        card_acc = kwargs["card_account"]
        pay_method = kwargs.get("payment_method", "tmoney")

        # Prepare customer data
        # Note: phone_number n'est pas inclus car FedaPay demande le numéro sur son interface
        customer_data = {
            "firstname": card_acc.holder_first_name or "N/A",
            "lastname": card_acc.holder_last_name or "N/A",
            "email": getattr(created_by_user, "email", None) or f"{kwargs['reference']}@cafette.temp",
        }

        # FedaPay mode: utiliser 'mtn' par défaut (TMoney)
        # L'utilisateur choisira TMoney ou Moov sur la page FedaPay
        fedapay_mode = pay_method if pay_method in ["mtn", "moov"] else "mtn"

        # Utiliser le callback_url fourni ou celui par défaut
        callback_base = kwargs.get(
            "callback_url") or f"https://{SITE_URL}/cards/fedapay/callback/"
        # S'assurer que l'URL se termine par un slash
        if not callback_base.endswith("/"):
            callback_base += "/"

        # Prepare transaction payload
        payload = {
            "description": f"Recharge carte {card_acc.card_number}",
            "amount": kwargs["amount"],
            "currency": {
                "iso": "XOF"  # West African CFA franc
            },
            "mode": fedapay_mode,  # Specify payment method
            "callback_url": callback_base,
            "redirect_url": f"{callback_base}?close=true",
            "customer": customer_data,
            "custom_metadata": {
                "card_account_id": str(card_acc.id),
                "reference": kwargs["reference"],
                "organization": str(kwargs["organization"].id),
                "payment_method": pay_method
            }
        }

        print("[DEBUG] Sending FedaPay transaction request:")
        print(json.dumps(payload, indent=2))

        try:
            response = requests.post(
                f"{FEDAPAY_API_URL}/transactions",
                headers=headers,
                json=payload,
                timeout=30,
            )

            response.raise_for_status()
            data = response.json()

            print("[DEBUG] FedaPay Response:")
            print(json.dumps(data, indent=2))

            # Extract transaction data
            transaction_data = data.get("v1/transaction", {})
            transaction_id = transaction_data.get("id")
            status = transaction_data.get("status", "pending")

            # FedaPay retourne payment_url et payment_token, pas token
            payment_url = transaction_data.get("payment_url")
            payment_token = transaction_data.get("payment_token")

            internal_status = FEDAPAY_STATUS_MAP.get(status, "pending")

            # L'URL de paiement est directement fournie par FedaPay
            # Sinon, on peut la construire avec le payment_token
            checkout_url = payment_url or (
                f"https://process.fedapay.com/{payment_token}" if payment_token else None
            )

            print(f"[DEBUG] Checkout URL généré: {checkout_url}")
            print(f"[DEBUG] Payment URL: {payment_url}")
            print(f"[DEBUG] Payment Token: {payment_token}")

            return {
                "reference": kwargs["reference"],
                "tx_reference": str(transaction_id),
                "status": internal_status,
                "message": "Transaction créée avec succès",
                "checkout_url": checkout_url,
                "token": payment_token,
            }

        except requests.exceptions.RequestException as e:
            print(f"[ERROR] FedaPay API request failed: {e}")
            if hasattr(e, 'response') and e.response is not None:
                try:
                    error_data = e.response.json()
                    print(f"[ERROR] FedaPay error response: {error_data}")
                    raise ValueError(error_data.get(
                        "message", "FedaPay API error"))
                except:
                    pass
            raise ValueError(f"Failed to connect to FedaPay: {str(e)}")

    # Use atomic transaction
    try:
        # Create a wrapper that passes payment_method and callback_url to _request
        def _request_with_method(**kwargs):
            kwargs['payment_method'] = payment_method
            if callback_url:
                kwargs['callback_url'] = callback_url
            return _request(**kwargs)

        result = _initiate_mobile_recharge(
            card_account=card_account,
            amount=amount,
            phone="N/A",  # FedaPay demande le numéro sur son interface
            network="FEDAPAY",
            created_by=created_by,
            operator_name=f"FEDAPAY-{payment_method.upper()}",
            reference_generator=_reference,
            request_callable=_request_with_method,
        )
        return result
    except Exception as e:
        print(f"[ERROR] FedaPay recharge initiation failed: {e}")
        raise


@csrf_exempt
def create_fedapay_recharge(request):
    """
    API endpoint to create a FedaPay recharge transaction
    """
    if request.method != "POST":
        return JsonResponse({"error": _("Invalid request method")}, status=405)

    try:
        data = json.loads(request.body)
        card_account_id = data.get("card_account_id")
        amount = int(data.get("amount"))
        payment_method = data.get("payment_method", "tmoney")  # tmoney ou moov
        callback_url = data.get("callback_url")  # URL de callback dynamique
    except Exception as e:
        return JsonResponse({"error": _("Invalid input"), "details": str(e)}, status=400)

    if not card_account_id or not amount:
        return JsonResponse({"error": _("Missing required fields")}, status=400)

    # Normaliser l'UUID en retirant les tirets (compatibilité SQLite)
    card_account_id_normalized = str(card_account_id).replace('-', '')
    print(f"[DEBUG create_fedapay_recharge] Original ID: {card_account_id}")
    print(
        f"[DEBUG create_fedapay_recharge] Normalized ID: {card_account_id_normalized}")

    try:
        # Use _base_manager to bypass organization filtering for FedaPay payments
        card_account = CardAccount._base_manager.get(
            pk=card_account_id_normalized)
        print(
            f"[DEBUG create_fedapay_recharge] Card found: {card_account.card_number}")
    except CardAccount.DoesNotExist:
        print(
            f"[DEBUG create_fedapay_recharge] Card NOT found with ID: {card_account_id_normalized}")
        return JsonResponse({"error": _("Card account not found")}, status=404)

    try:
        response = create_fedapay_recharge_for_api(
            card_account=card_account,
            amount=amount,
            payment_method=payment_method,
            callback_url=callback_url,
            created_by=getattr(
                request, "user", None) if request.user.is_authenticated else None
        )
        return JsonResponse(response)
    except Exception as e:
        return JsonResponse({"error": _("Failed to initiate recharge"), "details": str(e)}, status=500)


def verify_signature(request_body, signature_header):
    computed = hmac.new(
        FEDAPAY_API_KEY.encode(),
        request_body,
        hashlib.sha256
    ).hexdigest()

    return hmac.compare_digest(computed, signature_header)


@csrf_exempt
def fedapay_callback(request):
    """
    Handle FedaPay webhook callbacks and redirections
    """
    print('[--- FEDAPAY CALLBACK RECEIVED ---]')

    # Handle redirect (GET)
    if request.method == "GET":
        from django.http import HttpResponse

        # Récupérer les paramètres de la requête
        status = request.GET.get('status', 'pending')
        transaction_id = request.GET.get('id', '')
        close = request.GET.get('close', '')

        # Vérifier et mettre à jour la transaction si un ID est fourni
        if transaction_id:
            print(
                f"[INFO] Verifying transaction {transaction_id} from GET callback")
            try:
                # Vérifier avec l'API FedaPay
                headers = {
                    "Authorization": f"Bearer {FEDAPAY_API_KEY}",
                    "Accept": "application/json",
                }

                verify_response = requests.get(
                    f"{FEDAPAY_API_URL}/transactions/{transaction_id}",
                    headers=headers,
                    timeout=15,
                )
                verify_response.raise_for_status()

                verified_tx = verify_response.json().get("v1/transaction", {})
                fedapay_status = verified_tx.get("status", "pending")
                metadata = verified_tx.get("custom_metadata", {}) or {}
                reference = metadata.get("reference")

                print(f"[INFO] Verified status from FedaPay: {fedapay_status}")
                print(f"[INFO] Reference: {reference}")

                if reference:
                    # Mettre à jour la transaction dans la base de données
                    new_status = FEDAPAY_STATUS_MAP.get(
                        fedapay_status, "pending")

                    # Chercher la recharge par référence interne (RechargeReference)
                    from cards.models import CardRecharge, RechargeReference
                    try:
                        # D'abord chercher via RechargeReference (utiliser _base_manager pour bypass tenant filter)
                        print(
                            f"[DEBUG] Searching RechargeReference for reference: {reference}")
                        recharge_ref = RechargeReference._base_manager.filter(
                            reference=reference).first()
                        print(
                            f"[DEBUG] RechargeReference found: {recharge_ref is not None}")

                        if recharge_ref:
                            recharge = recharge_ref.card_recharge
                            print(
                                f"[INFO] Found recharge via RechargeReference: {recharge.id}")
                        else:
                            # Fallback: chercher directement par reference (pour compatibilité)
                            print(
                                f"[DEBUG] Fallback: searching CardRecharge by reference field")
                            recharge = CardRecharge._base_manager.filter(
                                reference=reference).first()
                            print(
                                f"[DEBUG] CardRecharge found by reference: {recharge is not None}")
                            if not recharge:
                                # Essayer avec tx_reference (l'ID FedaPay)
                                print(
                                    f"[DEBUG] Trying with transaction_id: {transaction_id}")
                                recharge = CardRecharge._base_manager.filter(
                                    reference=str(transaction_id)).first()
                                print(
                                    f"[DEBUG] CardRecharge found by transaction_id: {recharge is not None}")

                        if recharge:
                            old_status = recharge.status
                            recharge.status = new_status
                            recharge.tx_reference = str(transaction_id)
                            recharge.save()

                            print(
                                f"[SUCCESS] Updated recharge {reference}: {old_status} -> {new_status}")

                            # Créditer le compte si le paiement est approuvé et n'était pas déjà complété
                            if old_status != "completed" and new_status == "completed":
                                print(
                                    f"[INFO] Crediting card {recharge.card_account.card_number} with {recharge.amount} FCFA")
                                card_account = CardAccount._base_manager.select_for_update().get(
                                    pk=recharge.card_account.pk)
                                old_balance = card_account.balance
                                card_account.balance += recharge.amount
                                card_account.save(update_fields=["balance"])
                                print(
                                    f"[SUCCESS] Card credited: {old_balance} -> {card_account.balance} FCFA")

                            # Utiliser le statut mis à jour pour la redirection
                            status = fedapay_status
                        else:
                            print(
                                f"[WARNING] Recharge not found for reference: {reference}")
                    except Exception as e:
                        print(f"[ERROR] Error updating recharge: {e}")
            except Exception as e:
                print(f"[ERROR] Error verifying transaction: {e}")

        # Construire l'URL de deep link
        deep_link = f"cafette://fedapay/callback?status={status}"
        if transaction_id:
            deep_link += f"&id={transaction_id}"
        if close:
            deep_link += f"&close={close}"

        # Créer une page HTML qui redirige automatiquement vers le deep link
        html_content = f"""
        <!DOCTYPE html>
        <html>
        <head>
            <meta charset="UTF-8">
            <meta name="viewport" content="width=device-width, initial-scale=1.0">
            <title>Redirection...</title>
            <style>
                body {{
                    font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif;
                    display: flex;
                    justify-content: center;
                    align-items: center;
                    min-height: 100vh;
                    margin: 0;
                    background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
                    color: white;
                }}
                .container {{
                    text-align: center;
                    padding: 2rem;
                }}
                .spinner {{
                    border: 4px solid rgba(255, 255, 255, 0.3);
                    border-top: 4px solid white;
                    border-radius: 50%;
                    width: 50px;
                    height: 50px;
                    animation: spin 1s linear infinite;
                    margin: 0 auto 1.5rem;
                }}
                @keyframes spin {{
                    0% {{ transform: rotate(0deg); }}
                    100% {{ transform: rotate(360deg); }}
                }}
                h1 {{
                    font-size: 1.5rem;
                    margin-bottom: 1rem;
                }}
                p {{
                    opacity: 0.9;
                    margin-bottom: 1.5rem;
                }}
                .manual-link {{
                    display: inline-block;
                    background: white;
                    color: #667eea;
                    padding: 0.75rem 1.5rem;
                    border-radius: 8px;
                    text-decoration: none;
                    font-weight: 600;
                    margin-top: 1rem;
                }}
            </style>
        </head>
        <body>
            <div class="container">
                <div class="spinner"></div>
                <h1>Retour à l'application...</h1>
                <p>Vous allez être redirigé automatiquement.</p>
                <a href="{deep_link}" class="manual-link">Ouvrir l'application manuellement</a>
            </div>
            <script>
                // Tenter la redirection immédiatement
                setTimeout(function() {{
                    window.location.href = "{deep_link}";
                }}, 500);

                // Si la redirection échoue après 3 secondes, afficher un message
                setTimeout(function() {{
                    document.querySelector('h1').textContent = "Redirection en attente";
                    document.querySelector('p').textContent = "Si l'application ne s'ouvre pas, cliquez sur le bouton ci-dessous.";
                }}, 3000);
            </script>
        </body>
        </html>
        """

        return HttpResponse(html_content)

    if request.method != "POST":
        return JsonResponse({"error": "Invalid request method"}, status=405)

    try:
        data = json.loads(request.body.decode("utf-8"))
        print("[FEDAPAY CALLBACK PAYLOAD]:", json.dumps(data, indent=2))

        entity = data.get("entity", {})
        transaction_id = entity.get("id")

        # 🔴 IMPORTANT: fallback for reference
        metadata = entity.get("custom_metadata", {}) or {}
        reference = metadata.get("reference") or entity.get("reference")

        if not reference or not transaction_id:
            return JsonResponse({"error": "Missing reference or transaction_id"}, status=400)

        print(f"[INFO] Verifying transaction {transaction_id}")

        # ✅ VERIFY with FedaPay API (SOURCE OF TRUTH)
        headers = {
            "Authorization": f"Bearer {FEDAPAY_API_KEY}",
            "Accept": "application/json",
        }

        verify_response = requests.get(
            f"{FEDAPAY_API_URL}/transactions/{transaction_id}",
            headers=headers,
            timeout=15,
        )
        verify_response.raise_for_status()

        verified_tx = verify_response.json().get("v1/transaction", {})
        fedapay_status = verified_tx.get("status", "pending")

        print(f"[INFO] Verified status from FedaPay: {fedapay_status}")

        new_status = FEDAPAY_STATUS_MAP.get(fedapay_status, "pending")

        # Find recharge
        try:
            recharge_ref = RechargeReference.objects.select_related(
                "card_recharge").get(reference=reference)
            recharge = recharge_ref.card_recharge
        except RechargeReference.DoesNotExist:
            return JsonResponse({"error": "Reference not found"}, status=404)

        # double processing
        if recharge.status == "completed":
            print(f"[INFO] Already completed: {reference}")
            return JsonResponse({"message": "Already processed"})

        print(f"[INFO] Updating: {recharge.status} → {new_status}")

        recharge.status = new_status
        recharge.payment_datetime = timezone.now()
        recharge.save(update_fields=["status", "payment_datetime"])

        if new_status == "completed":
            print(f"[SUCCESS] Payment confirmed → signal will credit account")

        return JsonResponse({
            "message": "Callback processed",
            "status": fedapay_status,
            "internal_status": new_status
        })

    except Exception as e:
        print("[FEDAPAY CALLBACK ERROR]", str(e))
        return JsonResponse({"error": "Internal server error", "details": str(e)}, status=500)


@login_required(login_url="accounts:login")
def verify_feda_transactions(request, txn_month=None):
    """
    Bulk verify pending FedaPay transactions for a given month.
    Uses ThreadPoolExecutor for parallel API calls but saves sequentially
    to avoid DB connection/thread-safety issues with Django ORM.
    """

    if not (request.user.is_superuser or request.user.is_platform_admin):
        return HttpResponse(status=403)

    # Prevent concurrent runs
    if not cache.add("fedapay:verify:lock", "1", timeout=600):
        msg = "Verification already running."
        if request.headers.get("HX-Request") == "true":
            return HttpResponse(
                "",
                status=204,
                headers={
                    "HX-Trigger": json.dumps({
                        "server_response": True,
                        "message_type": "info",
                        "message": msg,
                    }),
                },
            )
        messages.info(request, msg)
        return redirect(request.META.get("HTTP_REFERER", "/"))

    try:
        if not txn_month:
            txn_month = current_month

        # Fetch only what we need
        verifiable_recharges = list(
            CardRecharge.objects.filter(
                created_at__gte=txn_month,
                payment_method="mobile",
            )
            .exclude(
                status__in=["completed",
                            # "cancelled"
                            ]
            ).values_list("id", "reference", named=True)
        )

        checked = len(verifiable_recharges)
        logger.info("Admin %s starting bulk verify: %s transactions",
                    request.user.username, checked)

        # Parallel API calls (I/O bound, safe to thread)
        with ThreadPoolExecutor(max_workers=10) as executor:
            api_results = list(executor.map(
                check_recharge, verifiable_recharges))

        # Sequential DB updates (Django ORM is NOT thread-safe for writes)
        verified_count = 0
        updated_count = 0

        with db_transaction.atomic():
            for recharge_data, result in zip(verifiable_recharges, api_results):
                if not result:
                    continue

                verified_count += 1
                new_status = result.get("new_status")
                old_status = result.get("old_status")
                fedapay_status = result.get("fedapay_status")

                # Skip if no actual status change
                if old_status == new_status:
                    logger.debug("REF=%s no change (%s)",
                                 recharge_data.reference, fedapay_status)
                    continue

                # Fetch fresh instance and save to trigger signals
                try:
                    recharge = CardRecharge.objects.get(pk=recharge_data.id)
                except CardRecharge.DoesNotExist:
                    logger.warning(
                        "Recharge %s disappeared during verification", recharge_data.reference)
                    continue

                recharge.status = new_status
                recharge.save(update_fields=["status", "updated_at"])

                updated_count += 1
                logger.info(
                    "Bulk verify: REF=%s %s → %s (FedaPay: %s)",
                    recharge_data.reference,
                    old_status,
                    new_status,
                    fedapay_status,
                )

        message = f"{updated_count} updated, {verified_count} verified out of {checked} checked."

        if request.headers.get("HX-Request") == "true":
            return HttpResponse(
                "",
                status=204,
                headers={
                    "HX-Trigger": json.dumps({
                        "server_response": True,
                        "message_type": "success",
                        "message": message,
                    }),
                },
            )

        messages.success(request, message)

    except Exception as e:
        logger.exception("Bulk verification failed")
        messages.error(request, f"Bulk verification failed: {str(e)}")

    finally:
        cache.delete("fedapay:verify:lock")

    return redirect(request.META.get("HTTP_REFERER", "/"))


@login_required(login_url="accounts:login")
def verify_feda_transaction(request, pk):
    """
    Manually verify and sync a single FedaPay transaction.
    Uses .save() to trigger post_save signals (e.g., card crediting).
    """

    if not (request.user.is_superuser or request.user.is_platform_admin):
        return HttpResponse(status=403)

    recharge = get_object_or_404(CardRecharge, pk=pk)

    try:
        result = verify_fedapay_txn(recharge.reference)

        if not result:
            messages.warning(request, "Verification returned no result.")
            return redirect(request.META.get("HTTP_REFERER", "/"))

        old_status = result.get("old_status")
        new_status = result.get("new_status")
        fedapay_status = result.get("fedapay_status", new_status)

        # No change — just inform
        if old_status == new_status:
            messages.info(
                request, f"Status unchanged at FedaPay: {fedapay_status}")
            return redirect(request.META.get("HTTP_REFERER", "/"))

        # Save to trigger signals (e.g., credit card on completed)
        recharge.status = new_status
        recharge.save(update_fields=["status", "updated_at"])

        # Deduplicate: update any other records sharing the same reference
        # Also use .save() to trigger signals for duplicates
        duplicates = CardRecharge.objects.filter(
            reference=recharge.reference
        ).exclude(pk=recharge.pk)

        for dup in duplicates:
            dup.status = new_status
            dup.save(update_fields=["status", "updated_at"])

        messages.success(
            request,
            f"Transaction updated: {old_status} → {new_status} "
            f"(FedaPay status: {fedapay_status})"
        )

        logger.info(
            "Verification Script %s automatically updated recharge %s: %s → %s",
            request.user.username,
            recharge.reference,
            old_status,
            new_status,
        )

    except Exception as e:
        logger.exception("Error verifying transaction %s", recharge.reference)
        messages.error(request, f"Error verifying transaction: {str(e)}")

    return redirect(request.META.get("HTTP_REFERER", "/"))


@csrf_exempt
def fedapay_payment_status(request, identifier):
    """
    Returns the current status of a FedaPay transaction
    + auto-verifies with FedaPay if still pending
    """
    cached = cache.get(f"fedapay:status:{identifier}")
    if cached:
        return JsonResponse(cached)

    recharge_ref = RechargeReference.objects.filter(
        reference=identifier
    ).select_related("card_recharge").first()

    recharge = recharge_ref.card_recharge if recharge_ref else CardRecharge.objects.filter(
        reference=identifier
    ).first()

    if not recharge:
        return JsonResponse({"error": "Invalid reference"}, status=404)

    # AUTO-VERIFY if still pending
    if recharge.status == "pending":
        if cache.add(f"fedapay:auto_verify:{recharge.id}", "1", timeout=5):
            try:
                headers = {
                    "Authorization": f"Bearer {FEDAPAY_API_KEY}",
                    "Accept": "application/json",
                }

                response = requests.get(
                    f"{FEDAPAY_API_URL}/transactions/{recharge.reference}",
                    headers=headers,
                    timeout=10,
                )

                if response.status_code == 200:
                    tx = response.json().get("v1/transaction", {})
                    fedapay_status = tx.get("status", "pending")
                    new_status = FEDAPAY_STATUS_MAP.get(
                        fedapay_status, "pending")

                    if new_status != recharge.status:
                        recharge.status = new_status
                        recharge.save(update_fields=["status"])

            except Exception as e:
                logger.warning("FedaPay auto verification failed: %s", e)

    status_messages = {
        "pending": f"Paiement en attente ({recharge.amount} FCFA).",
        "completed": "Paiement effectué avec succès.",
        "failed": "Le paiement a échoué. Veuillez réessayer.",
        "canceled": "Le paiement a été annulé.",
    }

    payload = {
        "status": recharge.status,
        "message": status_messages.get(recharge.status, f"Statut: {recharge.status}"),
        "amount": recharge.amount,
        "reference": recharge.reference,
        "payment_operator": recharge.payment_operator,
    }
    cache.set(f"fedapay:status:{identifier}", payload, timeout=3)
    return JsonResponse(payload)


def verify_fedapay_signature(payload: bytes, signature: str, secret: str) -> bool:
    """
    Verify FedaPay webhook signature using HMAC-SHA256.
    FedaPay signs payloads with your webhook secret.
    """
    if not signature or not secret:
        return False

    # FedaPay uses HMAC-SHA256 with the webhook secret
    expected_signature = hmac.new(
        secret.encode("utf-8"),
        payload,
        hashlib.sha256
    ).hexdigest()

    return hmac.compare_digest(expected_signature, signature)


@csrf_exempt
def fedapay_webhook(request):
    """
    Handle FedaPay webhook events and redirections.

    FedaPay sends:
    - POST: Webhook events with signature in X-FEDAPAY-SIGNATURE header
    - GET: Redirect after payment with status and id params
    """
    print("[--- FEDAPAY WEBHOOK RECEIVED ---]")

    # =========================================================================
    # HANDLE REDIRECT (GET) - User returning from payment page
    # =========================================================================
    if request.method == "GET":
        return _handle_get_redirect(request)

    # =========================================================================
    # HANDLE WEBHOOK EVENT (POST) - Server-to-server notification
    # =========================================================================
    if request.method != "POST":
        return JsonResponse({"error": "Invalid request method"}, status=405)

    # 1. Verify signature first (security)
    signature = request.headers.get("X-FEDAPAY-SIGNATURE", "")
    payload = request.body

    if not verify_fedapay_signature(payload, signature, FEDAPAY_WEBHOOK_SECRET):
        print("[ERROR] Invalid webhook signature")
        return JsonResponse({"error": "Invalid signature"}, status=400)

    # 2. Parse payload
    try:
        data = json.loads(payload.decode("utf-8"))
    except json.JSONDecodeError:
        return JsonResponse({"error": "Invalid JSON payload"}, status=400)

    print("[FEDAPAY WEBHOOK PAYLOAD]:", json.dumps(data, indent=2))

    # 3. Validate event structure
    event_name = data.get("event", data.get("name", ""))
    entity = data.get("entity", {})

    if not event_name:
        return JsonResponse({"error": "Missing event name"}, status=400)

    # Only process transaction events
    if not event_name.startswith("transaction."):
        print(f"[INFO] Ignoring non-transaction event: {event_name}")
        return JsonResponse({"message": "Event ignored", "event": event_name})

    # 4. Extract transaction data
    transaction_id = entity.get("id")
    metadata = entity.get("custom_metadata", {}) or {}
    reference = metadata.get("reference") or entity.get("reference")

    if not reference or not transaction_id:
        return JsonResponse({"error": "Missing reference or transaction_id"}, status=400)

    print(
        f"[INFO] Processing event '{event_name}' for transaction {transaction_id}, reference {reference}")

    # 5. Idempotency check - prevent double processing
    from cards.models import CardRecharge, RechargeReference

    try:
        recharge_ref = RechargeReference.objects.select_related(
            "card_recharge").get(reference=reference)
        recharge = recharge_ref.card_recharge

        if recharge.status == "completed":
            print(f"[INFO] Already completed: {reference}")
            return JsonResponse({"message": "Already processed", "status": "completed"})
    except RechargeReference.DoesNotExist:
        return JsonResponse({"error": "Reference not found"}, status=404)

    # 6. Verify with FedaPay API (source of truth)
    try:
        headers = {
            "Authorization": f"Bearer {FEDAPAY_API_KEY}",
            "Accept": "application/json",
        }

        verify_response = requests.get(
            f"{FEDAPAY_API_URL}/v1/transactions/{transaction_id}",
            headers=headers,
            timeout=15,
        )
        verify_response.raise_for_status()

        verified_data = verify_response.json()
        verified_tx = verified_data.get("v1/transaction", verified_data)
        fedapay_status = verified_tx.get("status", "pending")

        print(f"[INFO] Verified status from FedaPay API: {fedapay_status}")

    except requests.RequestException as e:
        print(f"[ERROR] Failed to verify transaction with FedaPay API: {e}")
        # Still return 200 to prevent retries, but log the error
        return JsonResponse({"error": "Verification failed", "details": str(e)}, status=200)

    # 7. Map status and update
    new_status = FEDAPAY_STATUS_MAP.get(fedapay_status, "pending")

    if recharge.status == new_status:
        print(f"[INFO] Status unchanged ({new_status}), skipping update")
        return JsonResponse({"message": "No status change", "status": new_status})

    # 8. Atomic update with credit logic
    try:
        with db_transaction.atomic():
            # Lock the row for update
            recharge = CardRecharge.objects.select_for_update().get(pk=recharge.pk)

            # Double-check after locking
            if recharge.status == "completed":
                return JsonResponse({"message": "Already processed (race condition)"})

            old_status = recharge.status
            recharge.status = new_status
            recharge.tx_reference = str(transaction_id)
            recharge.payment_datetime = timezone.now()
            recharge.save(
                update_fields=["status", "tx_reference", "payment_datetime"])

            # Credit card if payment completed
            if old_status != "completed" and new_status == "completed":
                card_account = recharge.card_account.__class__.objects.select_for_update().get(
                    pk=recharge.card_account.pk
                )
                old_balance = card_account.balance
                card_account.balance += recharge.amount
                card_account.save(update_fields=["balance"])

                print(
                    f"[SUCCESS] Card {card_account.card_number} credited: {old_balance} -> {card_account.balance} FCFA")

            print(
                f"[SUCCESS] Recharge {reference} updated: {old_status} -> {new_status}")

    except Exception as e:
        print(f"[ERROR] Database update failed: {e}")
        return JsonResponse({"error": "Update failed", "details": str(e)}, status=500)

    # 9. Return 200 OK to acknowledge receipt (prevents retries)
    return JsonResponse({
        "message": "Webhook processed",
        "event": event_name,
        "status": fedapay_status,
        "internal_status": new_status,
        "reference": reference
    })


def _handle_get_redirect(request):
    """
    Handle user redirect after payment (callback_url).
    This is for UX only - actual processing happens via webhook POST.
    """
    status = request.GET.get("status", "pending")
    transaction_id = request.GET.get("id", "")
    close = request.GET.get("close", "")

    # Optional: Verify and update if needed (same logic as before)
    if transaction_id:
        print(f"[INFO] Redirect verification for transaction {transaction_id}")
        # ... (keep your existing GET verification logic or simplify)

    # Build deep link for mobile app
    deep_link = f"cafette://fedapay/webhook?status={status}"
    if transaction_id:
        deep_link += f"&id={transaction_id}"
    if close:
        deep_link += f"&close={close}"

    # Return HTML redirect page
    html_content = f"""
    <!DOCTYPE html>
    <html>
    <head>
        <meta charset="UTF-8">
        <meta name="viewport" content="width=device-width, initial-scale=1.0">
        <title>Redirection...</title>
        <style>
            body {{
                font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif;
                display: flex;
                justify-content: center;
                align-items: center;
                min-height: 100vh;
                margin: 0;
                background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
                color: white;
            }}
            .container {{
                text-align: center;
                padding: 2rem;
            }}
            .spinner {{
                border: 4px solid rgba(255, 255, 255, 0.3);
                border-top: 4px solid white;
                border-radius: 50%;
                width: 50px;
                height: 50px;
                animation: spin 1s linear infinite;
                margin: 0 auto 1.5rem;
            }}
            @keyframes spin {{
                0% {{ transform: rotate(0deg); }}
                100% {{ transform: rotate(360deg); }}
            }}
            h1 {{ font-size: 1.5rem; margin-bottom: 1rem; }}
            p {{ opacity: 0.9; margin-bottom: 1.5rem; }}
            .manual-link {{
                display: inline-block;
                background: white;
                color: #667eea;
                padding: 0.75rem 1.5rem;
                border-radius: 8px;
                text-decoration: none;
                font-weight: 600;
                margin-top: 1rem;
            }}
        </style>
    </head>
    <body>
        <div class="container">
            <div class="spinner"></div>
            <h1>Retour à l'application...</h1>
            <p>Vous allez être redirigé automatiquement.</p>
            <a href="{deep_link}" class="manual-link">Ouvrir l'application manuellement</a>
        </div>
        <script>
            setTimeout(function() {{
                window.location.href = "{deep_link}";
            }}, 500);
            setTimeout(function() {{
                document.querySelector('h1').textContent = "Redirection en attente";
                document.querySelector('p').textContent = "Si l'application ne s'ouvre pas, cliquez sur le bouton ci-dessous.";
            }}, 3000);
        </script>
    </body>
    </html>
    """

    return HttpResponse(html_content)


# -------------------------------
# Mobile Recharge Via CASHPAY (SEMOA) views
# -------------------------------
SITE_URL = settings.SITE_URL
SEMOA_TOKEN = config("SEMOA_TOKEN").strip()
SEMOA_BASE_URL = config("SEMOA_BASE_URL")
SEMOA_AUTH_URL = config("SEMOA_AUTH_URL")
SEMOA_ORDERS_URL = config("SEMOA_ORDERS_URL")
SEMOA_USERNAME = config("SEMOA_USERNAME")
SEMOA_PASSWORD = config("SEMOA_PASSWORD")
SEMOA_CLIENT_ID = config("SEMOA_CLIENT_ID")
SEMOA_CLIENT_SECRET = config("SEMOA_CLIENT_SECRET")

# Map network names to Semoa gateway UUIDs
SEMOA_GATEWAY_MAPPING = {
    "FLOOZ": "016eb63c-f29d-4384-92e4-b1bd37ef69f8",
    "TMONEY": "e2daf18d-b8d8-42b7-ac42-e3ab8bdb95c1",
    "CORIS MONEY": "f2e0677e-acc4-45c6-9cf3-adcea8b4384a"
}


def get_cashpay_access_token():
    try:
        response = requests.post(
            SEMOA_AUTH_URL,
            json={
                "username": SEMOA_USERNAME,
                "password": SEMOA_PASSWORD,
                "client_id": SEMOA_CLIENT_ID,
                "client_secret": SEMOA_CLIENT_SECRET,
            },
            timeout=10,
        )
        response.raise_for_status()
        data = response.json()
        access_token = data.get("access_token")
        return access_token.strip() if access_token else None
    except Exception as e:
        logger.error("Failed to fetch Semoa access token: %s", e)
        return None


def create_cashpay_recharge_for_api(card_account, amount, network, phone, created_by=None):
    def _reference(org):
        now = timezone.now()
        return f"{org.card_prefix}_{now:%y%m%d%H%M%S}_{org.next_card_recharge_number:04d}"

    def _request(**kwargs):
        network_code = (kwargs["network"] or "").upper()
        gateway_reference = SEMOA_GATEWAY_MAPPING.get(network_code)
        if not gateway_reference:
            raise ValueError(f"Invalid network provider: {network_code}")

        access_token = get_cashpay_access_token()
        if not access_token:
            raise ValueError("Failed to authenticate with Semoa.")

        # Normalize phone
        normalized_phone = "".join(filter(str.isdigit, kwargs["phone"]))
        if not normalized_phone.startswith("228"):
            normalized_phone = f"228{normalized_phone.lstrip('0')}"
        normalized_phone = f"+{normalized_phone}"

        created_by_user = kwargs.get("created_by")
        payload = {
            "amount": kwargs["amount"],
            "currency": "FCFA",
            "reference": kwargs["reference"],
            "description": f"Mobile Recharge for card {kwargs['card_account'].id}",
            "client": {
                "phone": normalized_phone,
                "firstname": getattr(created_by_user, "first_name", "N/A") or "N/A",
                "lastname": getattr(created_by_user, "last_name", "N/A") or "N/A",
            },
            "gateway": {"reference": gateway_reference},
            "callback_url": f"https://{SITE_URL}/cards/cashpay-callback/",
            "redirect_url": f"https://{SITE_URL}/cards/cashpay-callback/",
        }

        # --- DEBUG LOGGING ---
        print(
            f"[DEBUG] Sending request to Semoa for reference {kwargs['reference']}")
        print("[DEBUG] Request payload:")
        print(json.dumps(payload, indent=2))

        try:
            response = requests.post(
                SEMOA_ORDERS_URL,
                headers={
                    "Content-Type": "application/json",
                    "Authorization": f"Bearer {access_token}",
                    "Accept": "application/json",
                },
                json=payload,
                timeout=30,
            )

            # Print raw response text first
            # print("[DEBUG] Raw response text:")
            # print(response.text)

            # Parse JSON response safely
            try:
                data = response.json()
            except ValueError:
                raise ValueError("Invalid JSON response from Semoa")

        except Exception as e:
            raise ValueError(f"Failed to reach Semoa: {e}")

        if response.status_code >= 400:
            raise ValueError(
                data.get("message") or data.get(
                    "detail") or f"Payment gateway error: {response.status_code}"
            )

        # Map Semoa's state to internal status
        state_map = {
            "Pending": "pending",
            "Success": "completed",
            "Failed": "failed",
            "Cancelled": "canceled",
        }
        semoa_state = data.get("state", "Pending")
        internal_status = state_map.get(semoa_state, "pending")

        return {
            "reference": data.get("merchant_reference") or payload["reference"],
            "tx_reference": data.get("order_reference") or data.get("merchant_reference"),
            "status": internal_status,
            "message": data.get("message", "Transaction initiated successfully"),
            "bill_url": data.get("bill_url"),
            "code": data.get("code"),
        }

    # Use atomic transaction to ensure recharge creation is safe
    try:
        return _initiate_mobile_recharge(
            card_account=card_account,
            amount=amount,
            phone=phone,
            network=network,
            created_by=created_by,
            operator_name=(network or "SEMOA").upper(),
            reference_generator=_reference,
            request_callable=_request,
        )
    except Exception as e:
        logger.error("Recharge initiation failed: %s", e)
        raise


# -------------------------------
# SEMOA/CashPay Recharge Functions
# -------------------------------
@csrf_exempt
def create_cashpay_recharge(request):
    # 1️ GET → render form
    if request.method == "GET":
        card_account_id = request.GET.get("card_account_id")
        return render(request, "card_recharge/mobile_form.html", {
            "card_account_id": card_account_id,
            "form_title": "Recharge Card Via Mobile",
            "form_subtitle": "Enter the mobile number and amount to proceed with your secure payment.",
        })

    # 2️ Only POST
    if request.method != "POST":
        return JsonResponse({"error": _("Invalid request method")}, status=405)

    # 3️ Parse POST data
    try:
        data = json.loads(request.body)
        card_account_id = data.get("card_account_id")
        amount = int(data.get("amount"))
        phone = data.get("phone")
        network = data.get("network")
    except Exception as e:
        return JsonResponse({"error": _("Invalid input"), "details": str(e)}, status=400)

    if not all([card_account_id, amount, phone, network]):
        return JsonResponse({"error": _("Missing required fields")}, status=400)

    # 4 Get CardAccount
    try:
        # Use _base_manager to bypass organization filtering for external payment providers
        card_account = CardAccount._base_manager.get(pk=card_account_id)
    except CardAccount.DoesNotExist:
        return JsonResponse({"error": _("Card account not found")}, status=404)

    # 5️ Use helper to create recharge + call CashPay
    try:
        response = create_cashpay_recharge_for_api(
            card_account=card_account,
            amount=amount,
            network=network,
            phone=phone,
            created_by=getattr(request, "user", None)
        )
        return JsonResponse(response)
    except Exception as e:
        return JsonResponse({"error": _("Failed to initiate recharge"), "details": str(e)}, status=500)


@csrf_exempt
def validate_corismoney_otp(request):
    if request.method != "POST":
        return JsonResponse({"error": _("Invalid method")}, status=405)

    try:
        data = json.loads(request.body)
        otp = data.get("otp")
        order_reference = data.get("tx_reference")  # IMPORTANT
        network = data.get("network")

        if not otp or not order_reference:
            return JsonResponse({"error": _("Missing OTP or reference")}, status=400)

        if network != "CORIS MONEY":
            return JsonResponse({"error": _("OTP only valid for CORIS")}, status=400)

        access_token = get_cashpay_access_token().strip()

        url = f"{SEMOA_BASE_URL}/orders/{order_reference}/codepin"

        payload = {
            "code": otp,
            "gateway": {
                "reference": SEMOA_GATEWAY_MAPPING["CORIS MONEY"]
            }
        }

        response = requests.post(
            url,
            headers={
                "Authorization": f"Bearer {access_token}",
                "Content-Type": "application/json",
                "Accept": "application/json",
            },
            json=payload,
            timeout=30,
        )

        data = response.json()

        return JsonResponse({
            "status": data.get("payment_status"),
            "message": data.get("payment_message"),
            "bill_url": data.get("bill_url"),
        })

    except Exception as e:
        return JsonResponse({"error": str(e)}, status=500)


@csrf_exempt
def cashpay_callback(request):
    print('--- CASHPAY CALLBACK RECEIVED ---')

    if request.method != "POST":
        return JsonResponse({"error": _("Invalid request method")}, status=405)

    try:
        # 1️⃣ Parse payload
        data = json.loads(request.body.decode("utf-8"))
        print("[CALLBACK RAW PAYLOAD]:", json.dumps(data, indent=2))

        token = data.get("token")
        if not token:
            return JsonResponse({"error": _("Missing token")}, status=400)

        # 2️⃣ Decode JWT
        try:
            decoded = jwt.decode(token, SEMOA_TOKEN, algorithms=["HS256"])
            print("[DECODED JWT]:", json.dumps(decoded, indent=2))
        except Exception as e:
            return JsonResponse({"error": _("Invalid token"), "details": str(e)}, status=400)

        # 3️⃣ Extract core fields
        reference = decoded.get(
            "merchant_reference") or decoded.get("order_reference")
        state = (decoded.get("state") or "").upper()
        received_amount = decoded.get("received_amount") or 0

        if not reference:
            return JsonResponse({"error": _("Missing reference")}, status=400)

        print(
            f"[INFO] Processing reference={reference}, state={state}, received_amount={received_amount}")

        # 4️⃣ Fetch recharge
        try:
            recharge_ref = RechargeReference.objects.select_related(
                "card_recharge").get(reference=reference)
            recharge = recharge_ref.card_recharge
        except RechargeReference.DoesNotExist:
            return JsonResponse({"error": _("Reference not found")}, status=404)

        # 5️⃣ Prevent overwriting completed payments
        if recharge.status == "completed":
            print(f"[INFO] Recharge {reference} already completed")
            return JsonResponse({"message": "Already processed"})

        # 6️⃣ SEMOA STATE → INTERNAL STATUS
        STATE_MAP = {
            "PAID": "completed",
            "EXCESS": "completed",
            "PARTIAL": "pending",
            "PENDING": "pending",
            "CANCELED": "canceled",
            "ERROR": "failed",
            "EXPIRED": "failed",
        }

        new_status = STATE_MAP.get(state.upper(), "pending").lower()

        # 7️⃣ SAFETY: if money received >= expected → force success
        if isinstance(received_amount, (int, float)) and received_amount >= recharge.amount:
            print("[INFO] Received full amount — forcing COMPLETED")
            new_status = "completed"

        # 8️⃣ Log transition
        print(f"[INFO] Updating status: {recharge.status} → {new_status}")

        # 9️⃣ Update recharge
        recharge.status = new_status
        recharge.reference = reference
        recharge.payment_datetime = timezone.now()
        recharge.save(
            update_fields=["status", "reference", "payment_datetime"])

        print(f"[SUCCESS] Recharge {reference} updated to '{new_status}'")

        return JsonResponse({
            "message": "Callback processed",
            "state": state,
            "internal_status": new_status
        })

    except Exception as e:
        print("[CALLBACK ERROR]", str(e))
        return JsonResponse({"error": _("Internal server error"), "details": str(e)}, status=500)


@csrf_exempt
def cashpay_payment_status(request, identifier):
    """
    Returns the current status of a CardRecharge.
    """
    recharge_ref = RechargeReference.objects.filter(
        reference=identifier
    ).select_related("card_recharge").first()

    recharge = recharge_ref.card_recharge if recharge_ref else CardRecharge.objects.filter(
        reference=identifier
    ).first()

    if not recharge:
        return JsonResponse({"error": _("Invalid reference")}, status=404)

    # Better status messages
    status_messages = {
        "pending": f"Payment is pending for {recharge.payment_operator or 'mobile payment'} ({recharge.amount} FCFA).",
        "completed": "Payment completed successfully.",
        "failed": "Payment failed. Please try again.",
        "canceled": "Payment was canceled.",
    }

    message = status_messages.get(
        recharge.status,
        f"Current status: {recharge.status}"
    )

    return JsonResponse({
        "status": recharge.status,
        "message": message,
        "amount": recharge.amount,
        "reference": recharge.reference,
        "payment_operator": recharge.payment_operator,
        "payment_phone_number": recharge.payment_phone_number,
    })


def _verify_cashpay_transaction(identifier):
    access_token = get_cashpay_access_token()

    headers = {
        "Authorization": f"Bearer {access_token}",
        "Accept": "application/json",
    }

    url = f"{SEMOA_ORDERS_URL}/{identifier}"
    response = requests.get(url, headers=headers, timeout=10)
    response.raise_for_status()
    data = response.json()

    recharge_ref = RechargeReference.objects.filter(
        reference=identifier
    ).select_related("card_recharge").first()

    recharge = recharge_ref.card_recharge if recharge_ref else CardRecharge.objects.filter(
        reference=identifier
    ).first()

    if not recharge:
        raise ValueError("Recharge not found")

    semoa_state = (data.get("state") or "").upper()

    STATE_MAP = {
        "PAID": "completed",
        "EXCESS": "completed",
        "PARTIAL": "pending",
        "PENDING": "pending",
        "CANCELED": "canceled",
        "ERROR": "failed",
        "EXPIRED": "failed",
    }

    new_status = STATE_MAP.get(semoa_state, "pending")

    payments = data.get("payments") or []
    first_payment = payments[0] if payments else {}
    received_amount = first_payment.get("amount", 0)

    if isinstance(received_amount, (int, float)) and received_amount >= recharge.amount:
        new_status = "completed"

    if recharge.status != "completed":
        recharge.status = new_status
        recharge.payment_operator = first_payment.get(
            "gateway", {}).get("libelle") or recharge.payment_operator
        recharge.reference = data.get(
            "merchant_reference") or recharge.reference

        datetime_value = data.get("date_update") or data.get("date_create")
        recharge.payment_datetime = parse_datetime(
            datetime_value) if datetime_value else timezone.now()

        recharge.save(update_fields=[
            "status",
            "payment_operator",
            "reference",
            "payment_datetime"
        ])

    return {
        "identifier": identifier,
        "status": new_status
    }


@csrf_exempt
def verify_cashpay_payment(request, identifier):
    """
    Verify a single CashPay payment using shared utility
    """
    try:
        result = _verify_cashpay_transaction(identifier)

        return JsonResponse({
            "status_str": result["status"],
            "message": f"Payment status: {result['status']}",
            "identifier": result["identifier"],
        })

    except ValueError as e:
        # Known errors (like recharge not found)
        return JsonResponse({
            "error": str(e)
        }, status=404)

    except requests.RequestException as e:
        print("[VERIFY ERROR]", str(e))
        return JsonResponse({
            "error": _("SEMOA API request failed"),
            "details": str(e)
        }, status=500)

    except Exception as e:
        print("[VERIFY INTERNAL ERROR]", str(e))
        return JsonResponse({
            "error": _("Internal server error"),
            "details": str(e)
        }, status=500)


@csrf_exempt
def verify_cashpay_payments(request):
    """
    Verify all pending CashPay payments using shared logic
    """

    verifiable_recharges = CardRecharge.objects.filter(
        payment_method='mobile',
        created_at__gte=current_month
    ).exclude(status="completed").select_related("recharge_reference")

    results = []

    for recharge in verifiable_recharges:
        identifier = getattr(
            recharge.recharge_reference, "reference", None
        ) or recharge.reference

        if not identifier:
            continue

        try:
            result = _verify_cashpay_transaction(identifier)
            results.append(result)
            print(f"[BULK VERIFY] {identifier} → {result['status']}")
        except Exception as e:
            print(f"[BULK VERIFY ERROR] {identifier}: {e}")
            continue

    return JsonResponse({
        "message": "Bulk verification completed",
        "results": results
    })


# -------------------------------
# Cancel Recharge Functions
# -------------------------------
@csrf_exempt
def cancel_card_recharge(request, identifier):
    """
    Cancel a pending CardRecharge. Only allowed if not completed.
    """
    if request.method != "POST":
        return JsonResponse({"error": _("Invalid method")}, status=405)

    recharge_ref = RechargeReference.objects.filter(
        reference=identifier).select_related("card_recharge").first()
    recharge = recharge_ref.card_recharge if recharge_ref else CardRecharge.objects.filter(
        reference=identifier).first()

    if not recharge:
        return JsonResponse({"error": _("Recharge not found")}, status=404)

    if recharge.status == "completed":
        return JsonResponse({"error": _("Cannot cancel a completed recharge")}, status=400)

    with transaction.atomic():
        recharge.status = "canceled"
        recharge.save(update_fields=["status"])

    return JsonResponse({
        "status": "canceled",
        "message": f"Recharge {identifier} has been canceled."
    })


# -------------------------------
# CardPurchase views
# -------------------------------
class CardPurchaseListView(BaseListView):
    model = CardPurchase
    template_name = "generic/index.html"
    partial_parent_directory = "generic"
    context_object_name = "objects"

    active_page = "card_purchase_page"
    title = _("Card Purchases")
    subtitle = _("Card Purchase history")
    header_paragraph = _("View recorded purchase transactions.")

    def get_queryset(self):
        qs = super().get_queryset().select_related(
            "sale", "sale__store", "sale__vendor", "sale__card_account"
        ).prefetch_related("items")

        store = self.request.GET.get("store")

        if store:
            qs = qs.filter(sale__store__name__icontains=store)

        return qs

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)

        context["object_crud_link"] = None
        context["model_update_url"] = None
        context["action_column_label"] = _("Détails")

        if not self.request.user.is_platform_admin:
            context["active_page"] = "card_purchase_page"

        return context


class CardPurchaseDetailView(BaseDetailView):
    model = CardPurchase
    template_name = "card_purchase/detail.html"
    context_object_name = "card_purchase"
    active_page = "card_page"

    def get_queryset(self):
        return super().get_queryset().select_related(
            "sale", "sale__store", "sale__vendor", "sale__card_account"
        ).prefetch_related(
            "items__sale_item__product_stock__product"
        )

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)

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

        context.update({
            "active_page": "purchase_page",
            "title": _("Card Purchase Details"),
            "subtitle": _("View purchase information"),
            "header_paragraph": _("This page displays purchase transaction details."),
            "is_parent_user": is_parent,
        })

        if not self.request.user.is_platform_admin:
            context["active_page"] = "card_purchase_page"

        context["object_crud_link"] = None

        return context


@login_required(login_url='accounts:login')
def card_purchases(request):
    """
    List of card purchases accessible by the parent, cardholder, or staff.
    """
    user = request.user
    current_profile = ""

    # Get profiles if they exist
    parent_profile = getattr(user, 'parent_profile', None)
    student_profile = getattr(user, 'student_profile', None)
    employee_profile = getattr(user, 'employee_profile', None)

    # Filter purchases according to role
    if parent_profile:
        current_profile = "parent"
        card_accounts = parent_profile.card_accounts.all()
        purchases = CardPurchase.objects.filter(
            sale__card_account__in=card_accounts
        )
    elif student_profile:
        current_profile = "cardholder"
        purchases = CardPurchase.objects.filter(
            sale__card_account=student_profile.card_account
        )
    elif employee_profile:
        current_profile = "cardholder"
        purchases = CardPurchase.objects.filter(
            sale__card_account=employee_profile.card_account
        )
    elif user.is_staff:
        current_profile = "staff"
        purchases = CardPurchase.objects.all()
    else:
        purchases = CardPurchase.objects.none()

    # Apply first_login filter if present
    first_login = getattr(user, 'first_login', None)
    if first_login:
        purchases = purchases.filter(created_at__gte=first_login)

    purchases = purchases.order_by('-created_at')

    context = {
        "active_page": "card_purchase_page",
        "model_icon": "fa-solid fa-cart-shopping",
        "title": _("Card Purchases"),
        "subtitle": _("Purchase History"),
        "header_paragraph": _("View purchases made with the accessible cards."),
        "purchases": purchases,
        "current_profile": current_profile,
    }

    # Render different template if cardholder
    if current_profile == 'cardholder':
        return render(request, 'cards/my_card_purchases.html', context)

    return render(request, 'cards/card_purchases.html', context)


@login_required(login_url="accounts:login")
def card_purchase_analytics(request):

    total_purchases = CardPurchase.objects.count()

    total_cost = CardPurchase.objects.aggregate(
        total=Sum("sale__total_amount")
    )["total"] or 0

    context = {
        "active_page": "card_page",
        "model_icon": "fa-solid fa-credit-card",
        "title": _("Card Purchase Analytics"),
        "header_paragraph": _(
            "Review purchase activity and card spending."
        ),
        "total_purchases": total_purchases,
        "total_cost": total_cost,
    }

    if not request.user.is_platform_admin:
        context["active_page"] = "purchase_stats_page"

    return render(request, "purchase/analytics.html", context)


# -----------------------------
# CardTransaction views
# -----------------------------
class CardTransactionListView(BaseListView):
    model = CardTransaction
    template_name = 'generic/index.html'
    partial_parent_directory = 'generic'
    context_object_name = 'objects'
    active_page = 'card_page'
    title = _("Card Transactions")
    subtitle = _("View all card transaction records")
    header_paragraph = _("""
        Track all card transactions, whether cash or mobile.
        See the party responsible, the initiator, and the transaction status
        to maintain accurate records for reporting and auditing.
    """)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["object_crud_link"] = None
        context["model_update_url"] = None

        if not self.request.user.is_platform_admin:
            context["active_page"] = "card_transaction_page"

        return context


class CardTransactionDetailView(BaseDetailView):
    model = CardTransaction
    template_name = 'card_transaction/detail.html'
    context_object_name = 'card_transaction'
    active_page = 'card_page'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['title'] = _('Card Transaction Details')
        context['subtitle'] = _(
            'View detailed information for this transaction')
        context["object_pk"] = None
        context["can_crud_object"] = False
        context["object_crud_link"] = None

        if not self.request.user.is_platform_admin:
            context["active_page"] = "card_account_page"

        return context


@login_required(login_url='accounts:login')
def card_transactions(request):
    """
    List of all card transactions accessible by the parent or cardholder.
    """
    user = request.user
    parent_profile = getattr(user, 'parent_profile', None)
    student_profile = getattr(user, 'student_profile', None)
    employee_profile = getattr(user, 'employee_profile', None)

    if parent_profile:
        card_accounts = parent_profile.card_accounts.all()
        transactions = CardTransaction.objects.filter(
            card_account__in=card_accounts, created_at__gte=user.first_login)
    elif student_profile:
        transactions = CardTransaction.objects.filter(
            card_account=student_profile.card_account, created_at__gte=user.first_login)
    elif employee_profile:
        transactions = CardTransaction.objects.filter(
            card_account=employee_profile.card_account, created_at__gte=user.first_login)
    elif user.is_staff:
        transactions = CardTransaction.objects.all()
    else:
        transactions = CardTransaction.objects.none()

    transactions = transactions.order_by('-created_at')

    context = {
        "active_page": "card_transactions_page",
        "model_icon": "fa-solid fa-exchange-alt",
        "title": _("Card Transactions"),
        "subtitle": _("Full Transaction History"),
        "header_paragraph": _("View all transactions from the accessible card accounts."),
        "transactions": transactions,
    }
    return render(request, 'cards/card_transactions.html', context)


@login_required(login_url="accounts:login")
def card_transaction_analytics(request):
    total_transactions = CardTransaction.objects.count()

    credits = CardTransaction.objects.filter(
        transaction_type="credit"
    ).aggregate(total=models.Sum("amount"))["total"] or 0

    debits = CardTransaction.objects.filter(
        transaction_type="debit"
    ).aggregate(total=models.Sum("amount"))["total"] or 0

    context = {
        "active_page": "card_page",
        "model_icon": "fa-solid fa-money-bill-transfer",
        "title": _("Card transaction Analytics"),
        "header_paragraph": _(
            "Overview of all card credits and debits."
        ),
        "total_transactions": total_transactions,
        "credits": credits,
        "debits": debits,
    }

    if not request.user.is_platform_admin:
        context["active_page"] = "stats_page"

    return render(request, "card_transaction/analytics.html", context)


def export_cards_by_qr_version(request, qr_version=1):
    """
    Django view to generate PDFs for a specific QR version
    and return them as a ZIP file.
    """
    # Step 1: Generate the cards
    generate_cards_for_qr_version(qr_version)

    # Step 2: Collect the generated PDF paths
    cards = CardAccount._base_manager.filter(qr_version=qr_version)
    pdf_files = []
    for card in cards:
        if card.card_file:
            path = os.path.join(settings.MEDIA_ROOT, card.card_file.name)
            if os.path.exists(path):
                pdf_files.append(path)

    if not pdf_files:
        return HttpResponse(f"No PDF files found for QR version {qr_version}", status=404)

    # Step 3: Create ZIP in memory
    zip_buffer = io.BytesIO()
    with zipfile.ZipFile(zip_buffer, "w") as zip_file:
        for pdf_path in pdf_files:
            filename = os.path.basename(pdf_path)
            zip_file.write(pdf_path, arcname=filename)

    # Step 4: Return as HTTP response
    zip_buffer.seek(0)
    response = HttpResponse(zip_buffer, content_type="application/zip")
    response['Content-Disposition'] = f'attachment; filename="cards_qr_{qr_version}.zip"'
    return response


# -----------------------------
# CardDebit views
# -----------------------------
class CardDebitListView(BaseListView):
    model = CardDebit
    template_name = 'generic/index.html'
    partial_parent_directory = 'generic'
    context_object_name = 'objects'
    active_page = 'card_page'
    object_crud_link = "cards:card-debit-create"
    object_crud_via_htmx = True
    title = _("Card Debits")
    subtitle = _("View all card debit records")
    header_paragraph = _(
        "Track all card debit transactions. "
        "See the party responsible, the initiator, and the transaction status "
        "to maintain accurate records for reporting and auditing."
    )

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        if not self.request.user.is_platform_admin:
            context["active_page"] = "card_debit_page"
        return context


class CardDebitDetailView(BaseDetailView):
    model = CardDebit
    template_name = 'card_debit/detail.html'
    context_object_name = 'card_debit'
    active_page = 'card_page'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['title'] = _('Card Debit Details')
        context['subtitle'] = _(
            'View detailed information for this card debit')
        if not self.request.user.is_platform_admin:
            context["active_page"] = "card_debit_page"
        return context


class CardDebitCreateView(BaseModelView, CreateView):
    model = CardDebit
    fields = ['card_account', 'amount', 'reason', 'reference', 'created_at']
    success_url = reverse_lazy('cards:card-debit-list')
    title = _("Add Card Debit")
    subtitle = _("Fill in the information to record a new debit")

    # -----------------------------
    # Pre-fill card_account if passed in GET
    # -----------------------------
    def get_initial(self):
        initial = super().get_initial()
        card_account_id = self.request.GET.get('card_account')
        if card_account_id:
            initial['card_account'] = card_account_id
        return initial

    # -----------------------------
    # Hide card_account field if pre-filled
    # -----------------------------
    def get_form(self, form_class=None):
        form = super().get_form(form_class)
        card_account_id = self.request.GET.get('card_account')
        if card_account_id:
            form.fields['card_account'].widget = forms.HiddenInput()
            form.fields['card_account'].label = ""
        return form

    # -----------------------------
    # Enforce server-side values for hidden fields
    # -----------------------------
    def form_valid(self, form):
        card_account_id = self.request.GET.get('card_account')
        if card_account_id:
            form.instance.card_account_id = card_account_id
        form.instance.created_by = self.request.user
        return super().form_valid(form)

    # -----------------------------
    # Return detailed form errors as JSON
    # -----------------------------
    def form_invalid(self, form):
        error_dict = form.errors.get_json_data()
        return HttpResponse(
            json.dumps({"success": False, "errors": error_dict}),
            content_type="application/json",
            status=400
        )


class CardDebitUpdateView(BaseModelView, UpdateView):
    model = CardDebit
    fields = ['amount', 'reason', 'reference', 'created_at']
    success_url = reverse_lazy('cards:card-debit-list')
    title = _("Edit Card Debit")
    subtitle = _("Update the debit information")


@login_required(login_url='login')
def point_of_debit(request):
    """
    Display card debit page (GET) and process debit (POST).
    """

    # -----------------------
    # HANDLE POST (CREATE DEBIT)
    # -----------------------
    if request.method == "POST":

        card_id = request.POST.get("card_account_id")
        amount = request.POST.get("amount")
        reason = request.POST.get("reason")
        reference = request.POST.get("reference")

        if not card_id or not amount:
            messages.error(request, _("Missing required fields"))
            return redirect(request.META.get("HTTP_REFERER", "/"))

        try:
            card_account = get_object_or_404(CardAccount, pk=card_id)
            amount = int(amount)

            if card_account.balance < amount:
                messages.error(request, _("Insufficient card balance"))
                return redirect(request.META.get("HTTP_REFERER", "/"))

            with transaction.atomic():
                debit = CardDebit.objects.create(
                    card_account=card_account,
                    amount=amount,
                    reason=reason,
                    reference=reference,
                    created_by=request.user
                )
                # Reduce balance immediately if you track it on CardAccount
                card_account.balance -= amount
                card_account.save(update_fields=["balance"])

            messages.success(request, _("Debit successful"))
            return redirect(request.META.get("HTTP_REFERER", "/"))

        except ValueError:
            messages.error(request, _("Invalid amount"))
            return redirect(request.META.get("HTTP_REFERER", "/"))

        except Exception:
            messages.error(request, _("Something went wrong"))
            return redirect(request.META.get("HTTP_REFERER", "/"))

    # -----------------------
    # HANDLE GET (SHOW PAGE)
    # -----------------------

    current_card_account = None
    card_account_id = request.GET.get("current_card_account")

    if card_account_id:
        current_card_account = get_object_or_404(
            CardAccount, pk=card_account_id
        )

    header_paragraph = _(
        "This page allows you to deduct money from customer cards securely. "
        "Select a card account, enter the amount to deduct, optionally provide a reason "
        "or reference, and confirm the transaction while keeping account balances updated."
    )
    title = _("Card Debit")
    subtitle = _("Deduct funds from customer cards")

    # Get organization
    current_org = getattr(request.user.profile, "current_organization", None) if hasattr(
        request.user, "profile") else None

    card_accounts = CardAccount.objects.all()

    context = {
        "model_icon": CardDebit.model_icon if hasattr(CardDebit, "model_icon") else "fa-money-bill-transfer",
        "active_page": "cards_page",
        "title": title,
        "subtitle": subtitle,
        "header_paragraph": header_paragraph,
        "card_accounts": card_accounts,
        "current_card_account": current_card_account,
        "organization": current_org,
    }

    if not request.user.is_platform_admin:
        context["active_page"] = "debit_point_page"

    return render(request, "card_debit/point_of_debit.html", context)


# -----------------------------
# CardSnapshot views
# -----------------------------
class CardSnapshotListView(BaseListView):
    model = CardSnapshot
    template_name = 'generic/index.html'
    partial_parent_directory = 'generic'
    context_object_name = 'objects'
    active_page = 'card_page'
    object_crud_link = "cards:card-snapshot-create"
    object_crud_via_htmx = True
    title = _("Card Snapshots")
    subtitle = _("View all card snapshots")
    header_paragraph = _(
        "Track historical snapshots of card accounts. "
        "Review total credits, debits, and balances at specific points in time "
        "for reconciliation and auditing."
    )

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["is_actionable"] = False
        if not self.request.user.is_platform_admin:
            context["active_page"] = "card_snapshot_page"
        return context


class CardSnapshotDetailView(BaseDetailView):
    model = CardSnapshot
    template_name = 'card_snapshot/detail.html'
    context_object_name = 'card_snapshot'
    active_page = 'card_page'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['title'] = _('Card Snapshot Details')
        context['subtitle'] = _(
            'View detailed information for this snapshot'
        )
        if not self.request.user.is_platform_admin:
            context["active_page"] = "card_snapshot_page"
        return context


class CardSnapshotCreateView(BaseModelView, CreateView):
    model = CardSnapshot
    fields = ['card_account', 'credits', 'debits',
              'balance', 'timestamp', 'created_at']
    success_url = reverse_lazy('cards:card-snapshot-list')
    title = _("Add Card Snapshot")
    subtitle = _("Record a new snapshot of a card account")

    def get_initial(self):
        initial = super().get_initial()
        card_account_id = self.request.GET.get('card_account')
        if card_account_id:
            initial['card_account'] = card_account_id
        return initial

    def get_form(self, form_class=None):
        form = super().get_form(form_class)
        card_account_id = self.request.GET.get('card_account')
        if card_account_id:
            form.fields['card_account'].widget = forms.HiddenInput()
            form.fields['card_account'].label = ""
        return form

    def form_valid(self, form):
        card_account_id = self.request.GET.get('card_account')
        if card_account_id:
            form.instance.card_account_id = card_account_id

        # Optional: auto-calculate balance
        # form.instance.balance = form.instance.credits - form.instance.debits

        return super().form_valid(form)

    def form_invalid(self, form):
        error_dict = form.errors.get_json_data()
        return HttpResponse(
            json.dumps({"success": False, "errors": error_dict}),
            content_type="application/json",
            status=400
        )


class CardSnapshotUpdateView(BaseModelView, UpdateView):
    model = CardSnapshot
    fields = ['credits', 'debits', 'balance', 'timestamp']
    success_url = reverse_lazy('cards:card-snapshot-list')
    title = _("Edit Card Snapshot")
    subtitle = _("Update snapshot details")


@require_POST
@staff_member_required
def normalize_card_balance_view(request, pk):
    card = get_object_or_404(CardAccount, pk=pk)

    normalize_cards_balances(card_numbers=[card.card_number], dry_run=False)

    messages.success(
        request,
        f"Balance normalized for card {card.card_number}"
    )

    return redirect(request.META.get('HTTP_REFERER'))


@staff_member_required
def export_normalizable_cards(request):
    from django.utils.translation import gettext as _
    """
    GET /admin/cards/balance-export/

    Dry-run check: exports all cards whose stored balance doesn't match
    calculated balance (recharges - debits - sales).
    Does NOT modify any data.
    """
    accounts = CardAccount._base_manager.all().order_by('card_number')
    discrepancies = []

    for account in accounts:
        total_recharges = (
            CardRecharge._base_manager
            .filter(card_account=account, status="completed", is_removed=False)
            .aggregate(total=Sum("amount"))["total"] or 0
        )

        total_debits = (
            CardDebit._base_manager
            .filter(card_account=account, is_removed=False)
            .aggregate(total=Sum("amount"))["total"] or 0
        )

        total_sales = (
            Sale._base_manager
            .filter(card_account=account, is_removed=False).exclude(status="cancelled")
            .aggregate(total=Sum("total_amount"))["total"] or 0
        )

        calculated_balance = total_recharges - total_debits - total_sales

        if account.balance != calculated_balance:
            discrepancies.append({
                'card_number': account.card_number,
                'recharges': total_recharges,
                'debits': total_debits,
                'sales': total_sales,
                'calculated_balance': calculated_balance,
                'current_balance': account.balance,
                'difference': calculated_balance - account.balance,
            })

    # Build xlsx
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Cards to Fix"

    headers = [
        _('Card Number'),
        _('Recharges'),
        _('Debits'),
        _('Sales'),
        _('Calculated Balance'),
        _('Current Balance'),
        _('Difference'),
    ]
    ws.append(headers)

    for d in discrepancies:
        ws.append([
            d['card_number'],
            d['recharges'],
            d['debits'],
            d['sales'],
            d['calculated_balance'],
            d['current_balance'],
            d['difference'],
        ])

    # Auto-width
    for col in ws.columns:
        max_length = 0
        col_letter = col[0].column_letter
        for cell in col:
            try:
                max_length = max(max_length, len(str(cell.value)))
            except:
                pass
        ws.column_dimensions[col_letter].width = max_length + 2

    # Response
    buffer = io.BytesIO()
    wb.save(buffer)
    buffer.seek(0)

    response = HttpResponse(
        buffer.getvalue(),
        content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
    )
    response['Content-Disposition'] = f'attachment; filename="cards_needing_fix_{discrepancies}.xlsx"'
    return response


@login_required(login_url='accounts:login')
def verify_feda_and_export_data(request):

    if not (
        request.user.is_superuser
        or request.user.is_platform_admin
    ):
        return HttpResponse(status=403)

    is_htmx = request.headers.get("HX-Request") == "true"

    # =========================
    # TIME WINDOW CHECK
    # =========================
    if not is_allowed_run_time():

        message = "Outside allowed schedule (Mon–Fri, 7am–7pm)."

        if is_htmx:
            return HttpResponse(
                "",
                status=204,
                headers={
                    "HX-Trigger": json.dumps({
                        "server_response": True,
                        "message_type": "info",
                        "message": message,
                    }),
                },
            )

        messages.info(request, message)
        return redirect(request.META.get("HTTP_REFERER", "/"))

    # =========================
    # LOCK (prevent duplicate runs)
    # =========================
    if not cache.add("fedapay:verify_export:lock", "1", timeout=3600):

        message = "Verification/export already running."

        if is_htmx:
            return HttpResponse(
                "",
                status=204,
                headers={
                    "HX-Trigger": json.dumps({
                        "server_response": True,
                        "message_type": "info",
                        "message": message,
                    }),
                },
            )

        messages.info(request, message)
        return redirect(request.META.get("HTTP_REFERER", "/"))

    try:

        # =========================
        # 1. FETCH TRANSACTIONS
        # =========================
        recharges = list(
            CardRecharge.objects.filter(
                payment_method='mobile',
                created_at__gte=current_month
            ).exclude(
                status__in=["completed",]
            ).values("id", "reference")
        )

        checked = len(recharges)
        processed_count = 0

        # =========================
        # 2. VERIFY FEDAPAY (PARALLEL)
        # =========================
        with ThreadPoolExecutor(max_workers=10) as executor:
            results = executor.map(check_recharge, recharges)

        for result in results:

            if not result:
                continue

            processed_count += 1

            print(
                f"REF={result.get('reference')} "
                f"STATUS={result.get('fedapay_status')}"
            )

        # =========================
        # 3. EXPORT DATA
        # =========================
        export_and_email_data()

        # =========================
        # RESPONSE MESSAGE
        # =========================
        message = (
            f"Processed {processed_count}/{checked} transactions "
            f"and export completed."
        )

        if is_htmx:
            return HttpResponse(
                "",
                status=204,
                headers={
                    "HX-Trigger": json.dumps({
                        "server_response": True,
                        "message_type": "success",
                        "message": message,
                    }),
                },
            )

        messages.success(request, message)
        return redirect(request.META.get("HTTP_REFERER", "/"))

    except Exception as e:

        logger.exception("Verify + export failed")

        message = f"Error: {str(e)}"

        if is_htmx:
            return HttpResponse(
                "",
                status=500,
                headers={
                    "HX-Trigger": json.dumps({
                        "server_response": True,
                        "message_type": "error",
                        "message": message,
                    }),
                },
            )

        messages.error(request, message)
        return redirect(request.META.get("HTTP_REFERER", "/"))

    finally:
        cache.delete("fedapay:verify_export:lock")
