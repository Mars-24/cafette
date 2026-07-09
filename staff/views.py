from django.views import View
from django.shortcuts import redirect, render, get_object_or_404
from django.db.models import Q
from django.urls import reverse_lazy
from django.utils.translation import gettext_lazy as _
from django.views.generic import CreateView, UpdateView, DetailView
from accounts.models import UserOrganizationRole
from base.mixins import AdminFilteringMixin, TabBuilderMixin
from base.views import BaseListView, BaseDetailView, BaseModelView
from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, redirect, render
from django.db import models
from cards.models import CardRecharge
from staff.models import StaffProfile
from stores.models import Sale


@login_required(login_url='accounts:login')
def staff_dashboard(request):
    header_paragraph = _(
        """
        Welcome to the staff dashboard, where you can monitor and manage all platform staff in one place.
        """
    )

    # Vendors
    total_vendors = UserOrganizationRole.objects.filter(
        role=UserOrganizationRole.Role.VENDOR
    ).count()

    active_vendors = UserOrganizationRole.objects.filter(
        role=UserOrganizationRole.Role.VENDOR,
        user__staff_profile__is_active=True
    ).count()

    # Supervisors
    total_supervisors = UserOrganizationRole.objects.filter(
        role=UserOrganizationRole.Role.SUPERVISOR
    ).count()

    active_supervisors = UserOrganizationRole.objects.filter(
        role=UserOrganizationRole.Role.SUPERVISOR,
        user__staff_profile__is_active=True
    ).count()

    # Cashiers
    total_cashiers = UserOrganizationRole.objects.filter(
        role=UserOrganizationRole.Role.CASHIER
    ).count()

    active_cashiers = UserOrganizationRole.objects.filter(
        role=UserOrganizationRole.Role.CASHIER,
        user__staff_profile__is_active=True
    ).count()

    context = {
        "active_page": "staff_page",
        "model_icon": "fa-solid fa-user-tie",
        "header_paragraph": header_paragraph,
        "title": _("Staff Dashboard"),
        "subtitle": _("Overview of platform staff"),
        "total_vendors": total_vendors,
        "active_vendors": active_vendors,
        "total_supervisors": total_supervisors,
        "active_supervisors": active_supervisors,
        "total_cashiers": total_cashiers,
        "active_cashiers": active_cashiers,
    }

    # Use new permission logic
    if not request.user.is_staff and not request.user.is_platform_admin:
        context["active_page"] = "supervisor_page"

    return render(request, 'staff/index.html', context)


# -----------------------------
# VendorProfile views
# -----------------------------
class StaffProfileListView(BaseListView):
    model = StaffProfile
    template_name = "generic/index.html"
    context_object_name = "objects"
    active_page = "staff_page"

    def get_role(self):
        role = self.request.GET.get("role")

        if role not in dict(UserOrganizationRole.Role.choices):
            return None

        return role

    def get_queryset(self):
        qs = super().get_queryset().select_related("user")
        role = self.get_role()
        current_org = getattr(self.request.user.profile, "current_organization", None)

        if role:
            qs = qs.filter(
                user__organization_roles__role=role,
                user__organization_roles__organization=current_org
            )

        return qs.distinct()

    def get_search_fields(self):
        return ["first_name", "last_name", "employee_id", "email"]

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)

        role = self.get_role()

        role_config = {
            UserOrganizationRole.Role.VENDOR: {
                "title": _("Vendors"),
                "subtitle": _("Manage your vendors"),
                "header": _("View and manage all vendors supplying your organization."),
            },
            UserOrganizationRole.Role.CASHIER: {
                "title": _("Cashiers"),
                "subtitle": _("Manage cashiers"),
                "header": _("Handle staff responsible for transactions and payments."),
            },
            UserOrganizationRole.Role.SUPERVISOR: {
                "title": _("Supervisors"),
                "subtitle": _("Manage supervisors"),
                "header": _("Oversee supervisory staff and their responsibilities."),
            },
            UserOrganizationRole.Role.ADMIN: {
                "title": _("Admins"),
                "subtitle": _("Manage administrators"),
                "header": _("Control administrative users with elevated permissions."),
            },
            None: {
                "title": _("Staff"),
                "subtitle": _("Manage platform staff"),
                "header": _("View, manage, and organize staff members across your organization."),
            }
        }

        config = role_config.get(role, role_config[None])

        context["title"] = config["title"]
        context["subtitle"] = config["subtitle"]
        context["header_paragraph"] = config["header"]
        context["role"] = role

        return context


class StaffProfileDetailView(TabBuilderMixin, AdminFilteringMixin, BaseDetailView):
    model = StaffProfile
    template_name = 'staff/detail.html'
    context_object_name = 'staff'
    active_page = 'staff_page'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['title'] = _('Staff Details')
        context['subtitle'] = _(
            'View detailed information for this staff member')

        if not self.request.user.is_staff and not self.request.user.is_platform_admin:
            context["active_page"] = "supervisor_page"

        # --------------------------
        # Tabs
        # --------------------------
        context["tabs"] = [
            self.build_tab(
                CardRecharge,
                id="recharges_tab",
                title=_("Recharges"),
                icon=CardRecharge.model_icon,
                model_container="card-recharge-list",
                model_create_url=None,
                show_add=False,
                model_list_url="cards:card-recharge-list",
                url_query_string=f"?origin=partial&created_by={self.object.user}",
            ),
            self.build_tab(
                Sale,
                id="purchases_tab",
                title=_("Sales"),
                icon=Sale.model_icon,
                model_create_url=None,
                show_add=False,
                model_container="card-purchase-list",
                model_list_url="cards:card-purchase-list",
                url_query_string=f"?origin=partial&created_by={self.object.user}",
            ),
        ]

        return context


class StaffProfileCreateView(BaseModelView, CreateView):
    model = StaffProfile
    fields = ['email', 'employee_id', 'organizations']
    success_url = reverse_lazy('staff:vendor-list')
    title = _("Add Staff Member")
    subtitle = _("Fill in the information to add a new staff member")


class StaffProfileUpdateView(BaseModelView, UpdateView):
    model = StaffProfile
    fields = ['email', 'employee_id', 'notes', 'organizations']
    success_url = reverse_lazy('staff:vendor-list')
    title = _("Edit Staff Member")
    subtitle = _("Update staff details")
