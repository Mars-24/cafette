from django.utils import timezone
from django.db.models import F, Sum
from django.db.models import Sum
from datetime import datetime, time
from django.db.models.functions import TruncDate, TruncHour
from django.db.models.functions import Abs
from django.db.models import Sum, Case, When, IntegerField
from django.utils.timezone import now, timedelta
from django.db.models.functions import TruncDay, TruncHour
from django.db.models import Sum, Count, Avg, F, Q
from django.views.decorators.http import require_POST
import json
from django.db import transaction
from django.http import JsonResponse
from django.utils.translation import gettext_lazy as _
from django.views.generic import CreateView, UpdateView
from django.urls import reverse_lazy
from base.views import BaseListView, BaseDetailView, BaseParentChildFormView, BaseModelView
from django.utils.translation import gettext as _
from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, redirect, render
from django.db import models

from cards.models import CardAccount, CardPurchase, CardPurchaseItem, CardRecharge, CardTransaction
from cards.utils import finalize_sale
from .forms import *
from .models import *


from django.core.paginator import Paginator
from django.db.models import Q


@login_required(login_url='accounts:login')
def products_menu(request):
    """
    Product menu with search, filters, and pagination
    """

    products_qs = Product.objects.filter(
        is_active=True
    ).select_related(
        'subcategory__category'
    )

    # ✅ SEARCH
    search_query = request.GET.get('q')
    if search_query:
        products_qs = products_qs.filter(
            Q(name__icontains=search_query) |
            Q(code_name__icontains=search_query)
        )

    # ✅ FILTERS
    category_id = request.GET.get('category')
    subcategory_id = request.GET.get('subcategory')

    if category_id:
        products_qs = products_qs.filter(subcategory__category_id=category_id)

    if subcategory_id:
        products_qs = products_qs.filter(subcategory_id=subcategory_id)

    # ✅ ORDERING
    products_qs = products_qs.order_by(
        'subcategory__category__name',
        'subcategory__name',
        'name'
    )

    # ✅ PAGINATION
    paginator = Paginator(products_qs, 12)
    page_number = request.GET.get('page')
    page_obj = paginator.get_page(page_number)

    # ✅ GROUP PAGINATED RESULTS
    products_by_category = {}
    for product in page_obj:
        cat = product.subcategory.category.name
        sub = product.subcategory.name

        products_by_category.setdefault(cat, {})
        products_by_category[cat].setdefault(sub, [])
        products_by_category[cat][sub].append(product)

    # ✅ FILTER DATA (for dropdowns)
    categories = ProductCategory.objects.all()
    subcategories = ProductSubcategory.objects.select_related('category').all()

    context = {
        "active_page": "products_menu_page",
        "model_icon": "fa-solid fa-utensils",
        "title": _("Menu Offered"),
        "subtitle": _("Explore our menu catalog and find your favorites"),
        "header_paragraph": _("Browse and search available products."),

        # data
        "products_by_category": products_by_category,
        "page_obj": page_obj,

        # filters
        "categories": categories,
        "subcategories": subcategories,
        "selected_category": category_id,
        "selected_subcategory": subcategory_id,
        "search_query": search_query,
    }

    return render(request, 'store/products_menu.html', context)


@login_required(login_url='accounts:login')
def store_dashboard(request):
    header_paragraph = _("""
    Welcome to the store dashboard, where you can monitor and manage all aspects of the organization's store in one place.
    From tracking inventory levels and reviewing sales performance to managing products and orders, this dashboard
    provides a clear overview to help you make informed decisions and keep daily operations running smoothly.
""")

    context = {
        "active_page": "store_page",
        "model_icon": "fa-solid fa-store",
        "header_paragraph": header_paragraph,
        "title": _("Store dashboard"),
        "subtitle": _("Overview of the school's store"),

    }
    return render(request, 'store/dashboard.html', context)


@login_required(login_url='accounts:login')
def store_reports(request):
    header_paragraph = _("""
    Welcome to the Store Analytics Center.
    Access detailed insights into product performance, category trends,
    sales growth, inventory efficiency, and revenue distribution.
    This dashboard helps you monitor key metrics, identify opportunities,
    and make data-driven decisions with confidence.
    """)

    context = {
        "active_page": "store_page",
        "model_icon": "fa-solid fa-chart-line",
        "header_paragraph": header_paragraph,
        "title": _("Store Analytics"),
        "subtitle": _("Product, Category & Sales Performance Insights"),
    }

    return render(request, 'store/reports.html', context)


@login_required(login_url="accounts:login")
def store_analytics(request):
    organization = request.user.profile.current_organization
    today = now().date()
    month_start = today.replace(day=1)
    last_30_days = today - timedelta(days=29)
    last_7_days = today - timedelta(days=6)
    last_24_hours = now() - timedelta(hours=24)

    header_paragraph = _(
        "Monitor real-time store performance: revenue trends, "
        "sales activity, inventory health, product demand, and losses."
    )

    # ------------------------------------------------
    # CORE COUNTS
    # ------------------------------------------------
    total_products = Product.objects.filter(
        organization=organization,
        is_active=True
    ).count()

    total_categories = ProductCategory.objects.count()

    sales_qs = Sale.objects.filter(
        card_account__organization=organization
    )

    total_sales = sales_qs.count()

    avg_sale_value = sales_qs.aggregate(
        avg=Avg("total_amount")
    )["avg"] or 0

    # ------------------------------------------------
    # REVENUE
    # ------------------------------------------------
    total_revenue = sales_qs.aggregate(total=Sum("total_amount"))["total"] or 0
    today_revenue = sales_qs.filter(created_at__date=today).aggregate(
        total=Sum("total_amount"))["total"] or 0
    monthly_revenue = sales_qs.filter(created_at__date__gte=month_start).aggregate(
        total=Sum("total_amount"))["total"] or 0
    last_7_days_revenue = sales_qs.filter(created_at__date__gte=last_7_days).aggregate(
        total=Sum("total_amount"))["total"] or 0
    last_24h_revenue = sales_qs.filter(created_at__gte=last_24_hours).aggregate(
        total=Sum("total_amount"))["total"] or 0

    # ------------------------------------------------
    # INVENTORY
    # ------------------------------------------------
    stocks = ProductStock.objects.filter(
        product__organization=organization,
        product__is_active=True
    )

    total_stock_quantity = stocks.aggregate(
        total=Sum("quantity"))["total"] or 0
    low_stock_products = stocks.filter(
        quantity__lte=F("product__min_stock_threshold")).count()
    overstocked_products = stocks.filter(
        quantity__gte=F("product__max_stock_threshold")).count()

    # ------------------------------------------------
    # TOP PRODUCTS
    # ------------------------------------------------
    top_products = (
        SaleItem.objects.filter(sale__card_account__organization=organization)
        .values("product_stock__product__name")
        .annotate(quantity=Sum("quantity"), revenue=Sum("total_price"))
        .order_by("-revenue")[:5]
    )

    # ------------------------------------------------
    # SALES BY CATEGORY
    # ------------------------------------------------
    sales_by_category = (
        SaleItem.objects.filter(sale__card_account__organization=organization)
        .values("product_stock__product__subcategory__category__name")
        .annotate(revenue=Sum("total_price"), quantity=Sum("quantity"))
        .order_by("-revenue")
    )

    # ------------------------------------------------
    # LOSSES
    # ------------------------------------------------
    # 1️⃣ Inventory exits not caused by a sale
    movement_loss_items = InventoryMovementItem.objects.filter(
        inventory_movement__organization=organization,
        inventory_movement__movement_type="exit",
        # inventory_movement__status="validated",
    ).exclude(inventory_movement__reason__iexact="sale")

    movement_loss_value = movement_loss_items.aggregate(
        total=Sum(F("quantity") * F("product_stock__product__cost"))
    )["total"] or 0

    # 2️⃣ Audit discrepancies (negative)
    audit_loss_items = InventoryAuditItem.objects.filter(
        inventory_audit__organization=organization,
        inventory_audit__status="validated",
        discrepancy__lt=0
    )

    audit_loss_value = audit_loss_items.aggregate(
        total=Sum(F("discrepancy") * F("product_stock__product__cost"))
    )["total"] or 0
    audit_loss_value = abs(audit_loss_value)

    total_loss_value = movement_loss_value + audit_loss_value

    # ------------------------------------------------
    # TIME SERIES FOR CHARTS
    # ------------------------------------------------
    daily_sales = (
        sales_qs.filter(created_at__date__gte=last_30_days)
        .annotate(day=TruncDay("created_at"))
        .values("day")
        .annotate(revenue=Sum("total_amount"), sales=Count("id"))
        .order_by("day")
    )

    weekly_sales = (
        sales_qs.filter(created_at__date__gte=last_7_days)
        .annotate(day=TruncDay("created_at"))
        .values("day")
        .annotate(revenue=Sum("total_amount"), sales=Count("id"))
        .order_by("day")
    )

    last_24h_sales = (
        sales_qs.filter(created_at__gte=last_24_hours)
        .annotate(hour=TruncDay("created_at"))  # or TruncHour if needed
        .values("hour")
        .annotate(revenue=Sum("total_amount"), sales=Count("id"))
        .order_by("hour")
    )

    context = {
        "active_page": "store_page",
        "model_icon": "fa-solid fa-chart-line",
        "title": _("Store Analytics"),
        "subtitle": _("Sales, Revenue, Inventory & Losses Overview"),
        "header_paragraph": header_paragraph,

        # KPIs
        "total_products": total_products,
        "total_categories": total_categories,
        "total_sales": total_sales,
        "avg_sale_value": avg_sale_value,
        "total_revenue": total_revenue,
        "today_revenue": today_revenue,
        "monthly_revenue": monthly_revenue,
        "last_7_days_revenue": last_7_days_revenue,
        "last_24h_revenue": last_24h_revenue,

        # Inventory
        "total_stock_quantity": total_stock_quantity,
        "low_stock_products": low_stock_products,
        "overstocked_products": overstocked_products,

        # Tables
        "top_products": top_products,
        "sales_by_category": sales_by_category,

        # Losses
        "total_loss_value": total_loss_value,
        "movement_loss_value": movement_loss_value,
        "audit_loss_value": audit_loss_value,

        # Charts
        "daily_sales": list(daily_sales),
        "weekly_sales": list(weekly_sales),
        "last_24h_sales": list(last_24h_sales),
    }

    if request.user.is_platform_admin:
        context["active_page"] = "store_stats_page"

    return render(request, "store/analytics.html", context)


# -------------------------------
# Store views
# -------------------------------
class StoreListView(BaseListView):
    model = Store
    template_name = 'generic/index.html'
    partial_parent_directory = 'generic'
    context_object_name = 'objects'
    active_page = 'store_page'
    title = _("Stores")
    subtitle = _("Manage stores")
    header_paragraph = _("""
        View and manage all stores linked to organizations.
        You can search and filter stores by name or organization.
    """)
    object_crud_link = "stores:store-create"
    object_crud_via_htmx = False

    def get_queryset(self):
        queryset = super().get_queryset()

        name = self.request.GET.get("name")
        organization = self.request.GET.get("organization")

        if name:
            queryset = queryset.filter(name__icontains=name)
        if organization:
            queryset = queryset.filter(
                organization__name__icontains=organization
            )

        return queryset

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        queryset = self.get_queryset()

        context['data_groups'] = [
            (_("Total Stores"), queryset.count(),
             "fa-solid fa-store", "blue"),
        ]

        return context


class StoreDetailView(BaseDetailView):
    model = Store
    template_name = 'store/detail.html'
    context_object_name = 'store'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        store = self.get_object()

        context['active_page'] = 'store_page'
        context['title'] = _('Store Details')
        context['subtitle'] = _('View store information')
        context['header_paragraph'] = _("""
            This page displays store details including its linked organization
            and physical address.
        """)

        context['organization'] = store.organization

        return context


class StoreCreateView(BaseModelView, CreateView):
    model = Store
    fields = ['organization', 'name', 'address']
    success_url = reverse_lazy('stores:store-list')
    title = _("Add Store")
    subtitle = _("Create a new store")
    header_paragraph = _(
        "Create a new store and link it to an organization."
    )


class StoreUpdateView(BaseModelView, UpdateView):
    model = Store
    fields = ['name', 'address']
    success_url = reverse_lazy('stores:store-list')
    title = _("Edit Store")
    subtitle = _("Edit store details")
    header_paragraph = _(
        "Update store information such as name or address."
    )


# -------------------------------
# Product Category views
# -------------------------------
class ProductCategoryListView(BaseListView):
    model = ProductCategory
    template_name = 'generic/index.html'
    partial_parent_directory = 'generic'
    context_object_name = 'objects'
    active_page = 'store_page'
    title = _("Product Categories")
    subtitle = _("Manage product categories")
    header_paragraph = _("View and manage all product categories.")
    model_stats_url = model.get_stats_url()

    def get_queryset(self):
        qs = super().get_queryset()
        name = self.request.GET.get("name")

        if name:
            qs = qs.filter(name__icontains=name)
        return qs

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)

        queryset = self.get_queryset()

        total_count = queryset.count()
        active_count = queryset.filter(is_active=True).count()
        inactive_count = queryset.filter(is_active=False).count()

        context["data_groups"] = [
            (
                _("Total Categories"),
                total_count,
                "fa-solid fa-table-list",
                "amber",
            ),
            (
                _("Active Categories"),
                active_count,
                "fa-solid fa-circle-check",
                "green",
            ),
            (
                _("Inactive Categories"),
                inactive_count,
                "fa-solid fa-circle-xmark",
                "red",
            ),
        ]

        if not self.request.user.is_platform_admin:
            context["active_page"] = "product_page"

        return context


class ProductCategoryDetailView(BaseDetailView):
    model = ProductCategory
    template_name = "product/category/detail.html"
    context_object_name = 'category'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context.update({
            "active_page": "store_page",
            "title": _("Category Details"),
            "subtitle": _("View category information"),
            "header_paragraph": _("This page displays category details."),
        })

        if not self.request.user.is_platform_admin:
            context["active_page"] = "product_page"

        return context


class ProductCategoryCreateView(BaseModelView, CreateView):
    model = ProductCategory
    fields = ["name", "description"]
    success_url = reverse_lazy("stores:product-category-list")
    title = _("Add Category")
    subtitle = _("Create a new product category")
    header_paragraph = _("Create a new category to group products.")


class ProductCategoryUpdateView(BaseModelView, UpdateView):
    model = ProductCategory
    fields = ["name", "description"]
    success_url = reverse_lazy("stores:product-category-list")
    title = _("Edit Category")
    subtitle = _("Edit category details")
    header_paragraph = _("Update the category information.")


@login_required(login_url="accounts:login")
def category_analytics(request):
    today = now().date()
    last_7_days = today - timedelta(days=6)
    last_30_days = today - timedelta(days=29)

    # ================= OVERVIEW =================
    total_categories = ProductCategory.objects.count()

    sales_by_category = (
        SaleItem.objects
        .values("product_stock__product__subcategory__category__name")
        .annotate(
            quantity=models.Sum("quantity"),
            revenue=models.Sum("total_price")
        )
        .order_by("-revenue")
    )

    # ================= WEEKLY =================
    weekly_sales = (
        SaleItem.objects
        .filter(sale__created_at__date__gte=last_7_days)
        .values("sale__created_at__date")
        .annotate(revenue=models.Sum("total_price"))
        .order_by("sale__created_at__date")
    )

    # ================= MONTHLY =================
    monthly_sales = (
        SaleItem.objects
        .filter(sale__created_at__date__gte=last_30_days)
        .values("sale__created_at__date")
        .annotate(revenue=models.Sum("total_price"))
        .order_by("sale__created_at__date")
    )

    context = {
        "active_page": "category_analytics",
        "model_icon": "fa-solid fa-layer-group",
        "title": _("Category Analytics"),
        "subtitle": _("Sales performance and trends by category"),

        "total_categories": total_categories,
        "sales_by_category": sales_by_category,
        "weekly_sales": weekly_sales,
        "monthly_sales": monthly_sales,
    }

    return render(request, "product/category/analytics.html", context)


# -------------------------------
# Product Subcategory views
# -------------------------------
class ProductSubcategoryListView(BaseListView):
    model = ProductSubcategory
    template_name = 'generic/index.html'
    partial_parent_directory = 'generic'
    context_object_name = 'objects'
    active_page = 'store_page'
    title = _("Product Subcategories")
    subtitle = _("Manage subcategories")
    header_paragraph = _("View and manage all product subcategories.")

    def get_queryset(self):
        qs = super().get_queryset()
        name = self.request.GET.get("name")
        category = self.request.GET.get("category")

        if name:
            qs = qs.filter(name__icontains=name)
        if category:
            qs = qs.filter(category__name__icontains=category)
        return qs

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        if not self.request.user.is_platform_admin:
            context["active_page"] = "product_page"

        return context


class ProductSubcategoryDetailView(BaseDetailView):
    model = ProductSubcategory
    template_name = "product/subcategory/detail.html"
    context_object_name = 'subcategory'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context.update({
            "active_page": "store_page",
            "title": _("Subcategory Details"),
            "subtitle": _("View subcategory information"),
            "header_paragraph": _("This page displays subcategory details."),
        })

        if not self.request.user.is_platform_admin:
            context["active_page"] = "product_page"

        return context


class ProductSubcategoryCreateView(BaseModelView, CreateView):
    model = ProductSubcategory
    fields = ["category", "name"]
    success_url = reverse_lazy("stores:product-subcategory-list")
    title = _("Add Subcategory")
    subtitle = _("Create a new subcategory")
    header_paragraph = _("Create a new subcategory under a category.")


class ProductSubcategoryUpdateView(BaseModelView, UpdateView):
    model = ProductSubcategory
    fields = ["category", "name"]
    success_url = reverse_lazy("stores:product-subcategory-list")
    title = _("Edit Subcategory")
    subtitle = _("Edit subcategory details")
    header_paragraph = _("Update the subcategory information.")


@login_required(login_url="accounts:login")
def subcategory_analytics(request):
    today = now().date()
    last_7_days = today - timedelta(days=6)
    last_30_days = today - timedelta(days=29)

    # ================= OVERVIEW =================
    total_subcategories = ProductSubcategory.objects.count()

    sales_by_subcategory = (
        SaleItem.objects
        .values("product_stock__product__subcategory__name")
        .annotate(
            quantity=models.Sum("quantity"),
            revenue=models.Sum("total_price")
        )
        .order_by("-revenue")
    )

    # ================= WEEKLY =================
    weekly_sales = (
        SaleItem.objects
        .filter(sale__created_at__date__gte=last_7_days)
        .values("sale__created_at__date")
        .annotate(revenue=models.Sum("total_price"))
        .order_by("sale__created_at__date")
    )

    # ================= MONTHLY =================
    monthly_sales = (
        SaleItem.objects
        .filter(sale__created_at__date__gte=last_30_days)
        .values("sale__created_at__date")
        .annotate(revenue=models.Sum("total_price"))
        .order_by("sale__created_at__date")
    )

    context = {
        "active_page": "subcategory_analytics",
        "model_icon": "fa-solid fa-tags",
        "title": _("Subcategory Analytics"),
        "subtitle": _("Sales performance and trends by subcategory"),

        "total_subcategories": total_subcategories,
        "sales_by_subcategory": sales_by_subcategory,
        "weekly_sales": weekly_sales,
        "monthly_sales": monthly_sales,
    }

    return render(request, "product/subcategory/analytics.html", context)


# -------------------------------
# Product views
# -------------------------------
class ProductListView(BaseListView):
    model = Product
    template_name = 'generic/index.html'
    partial_parent_directory = 'generic'
    context_object_name = 'objects'
    active_page = 'store_page'
    title = _("Products")
    subtitle = _("Manage products")
    header_paragraph = _("View and manage all products.")

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)

        if not self.request.user.is_platform_admin:
            context["active_page"] = "stores_page"

        return context


class ProductDetailView(BaseDetailView):
    model = Product
    template_name = "product/detail.html"
    context_object_name = 'product'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context.update({
            "active_page": "store_page",
            "title": _("Product Details"),
            "subtitle": _("View product information"),
            "header_paragraph": _("This page displays product details and pricing."),
        })

        if not self.request.user.is_platform_admin:
            context["active_page"] = "product_page"

        return context


class ProductCreateView(BaseModelView, CreateView):
    model = Product
    fields = [
        "subcategory", "name", "code_name",
        "price", "image", "is_active", "is_reservable", "description",
    ]
    success_url = reverse_lazy("stores:product-list")
    title = _("Add Product")
    subtitle = _("Create a new product")
    header_paragraph = _("Create a new product item.")


class ProductUpdateView(BaseModelView, UpdateView):
    model = Product
    fields = [
        "subcategory", "name", "code_name",
        "price", "image", "is_active", "is_reservable", "description",
    ]
    success_url = reverse_lazy("stores:product-list")
    title = _("Edit Product")
    subtitle = _("Edit product details")
    header_paragraph = _("Update the product information.")


class ProductStockListView(BaseListView):
    model = ProductStock
    template_name = "generic/index.html"
    partial_parent_directory = "generic"
    context_object_name = "objects"
    active_page = "store_page"
    title = _("Product Stocks")
    subtitle = _("Manage product stock levels")
    header_paragraph = _("View and manage stock quantities for all products.")

    def get_queryset(self):
        qs = super().get_queryset().select_related(
            "product", "product__subcategory", "product__subcategory__category")
        product_name = self.request.GET.get("product_name")
        if product_name:
            qs = qs.filter(product__name__icontains=product_name)
        return qs

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["object_crud_link"] = None

        if not self.request.user.is_staff and self.request.user.role not in ["admin", "super_admin"]:
            context["active_page"] = "product_stock_page"

        return context


class ProductStockDetailView(BaseDetailView):
    model = ProductStock
    template_name = "product/stock/detail.html"
    context_object_name = 'product_stock'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context.update({
            "active_page": "store_page",
            "title": _("Product Stock Details"),
            "subtitle": _("View stock information"),
            "header_paragraph": _("This page shows stock information and quantity for the product."),
        })
        if not self.request.user.is_staff and self.request.user.role not in ["admin", "super_admin"]:
            context["active_page"] = "product_stock_page"
        return context


class ProductStockUpdateView(BaseModelView, UpdateView):
    model = ProductStock
    fields = ["price", "cost"]
    success_url = reverse_lazy("stores:product-stock-list")
    title = _("Edit Product Stock")
    subtitle = _("Update stock details")
    header_paragraph = _(
        "Edit the price or cost of the product stock. Quantity is managed automatically.")


@login_required(login_url="accounts:login")
def product_analytics(request):
    organization = request.user.profile.current_organization

    today = now().date()
    last_30_days = today - timedelta(days=29)
    last_7_days = today - timedelta(days=6)

    # ======================================================
    # BASE QUERYSETS
    # ======================================================
    products_qs = Product.objects.filter(
        organization=organization,
        is_active=True
    )

    sales_qs = Sale.objects.filter(
        card_account__organization=organization
    )

    sale_items_qs = SaleItem.objects.filter(
        sale__card_account__organization=organization
    )

    stocks_qs = ProductStock.objects.filter(
        product__organization=organization,
        product__is_active=True
    )

    # ======================================================
    # CORE KPIs
    # ======================================================
    total_products = products_qs.count()

    total_stock_quantity = stocks_qs.aggregate(
        total=Sum("quantity")
    )["total"] or 0

    low_stock_products = stocks_qs.filter(
        quantity__lte=F("product__min_stock_threshold")
    ).count()

    overstocked_products = stocks_qs.filter(
        quantity__gte=F("product__max_stock_threshold")
    ).count()

    products_with_no_sales = products_qs.exclude(
        id__in=sale_items_qs.values("product_stock__product_id")
    ).count()

    # ======================================================
    # SALES PERFORMANCE
    # ======================================================
    product_sales = (
        sale_items_qs
        .values(
            "product_stock__product__id",
            "product_stock__product__name"
        )
        .annotate(
            quantity_sold=Sum("quantity"),
            revenue=Sum("total_price"),
            sales_count=Count("sale", distinct=True),
        )
        .order_by("-revenue")
    )

    top_products = product_sales[:5]
    worst_products = product_sales.order_by("revenue")[:5]

    # ======================================================
    # LOSSES (Inventory exits NOT linked to sales + audit discrepancies)
    # ======================================================

    # 1️⃣ Inventory exits not tied to a sale
    inventory_losses = (
        InventoryMovementItem.objects.filter(
            inventory_movement__organization=organization,
            inventory_movement__movement_type="exit",
            # inventory_movement__status="validated",
        )
        .exclude(
            inventory_movement__reference__startswith="SALE"
        )
        .values("product_stock__product__name")
        .annotate(
            lost_quantity=Sum("quantity")
        )
    )

    # 2️⃣ Audit discrepancies (negative only)
    audit_losses = (
        InventoryAuditItem.objects.filter(
            inventory_audit__organization=organization,
            discrepancy__lt=0
        )
        .values("product_stock__product__name")
        .annotate(
            lost_quantity=Sum(F("discrepancy") * -1)
        )
    )

    # ======================================================
    # SALES BY CATEGORY & SUBCATEGORY
    # ======================================================
    sales_by_category = (
        sale_items_qs
        .values("product_stock__product__subcategory__category__name")
        .annotate(
            revenue=Sum("total_price"),
            quantity=Sum("quantity"),
        )
        .order_by("-revenue")
    )

    sales_by_subcategory = (
        sale_items_qs
        .values("product_stock__product__subcategory__name")
        .annotate(
            revenue=Sum("total_price"),
            quantity=Sum("quantity"),
        )
        .order_by("-revenue")
    )

    # ======================================================
    # TIME SERIES (FOR CHARTS)
    # ======================================================
    daily_product_sales = (
        sale_items_qs
        .filter(sale__created_at__date__gte=last_30_days)
        .annotate(day=TruncDay("sale__created_at"))
        .values("day")
        .annotate(
            quantity=Sum("quantity"),
            revenue=Sum("total_price"),
        )
        .order_by("day")
    )

    weekly_product_sales = (
        sale_items_qs
        .filter(sale__created_at__date__gte=last_7_days)
        .annotate(day=TruncDay("sale__created_at"))
        .values("day")
        .annotate(
            quantity=Sum("quantity"),
            revenue=Sum("total_price"),
        )
        .order_by("day")
    )

    # ======================================================
    # CONTEXT
    # ======================================================
    context = {
        "active_page": "product_page",
        "model_icon": "fa-solid fa-boxes-stacked",
        "title": _("Product Analytics"),
        "subtitle": _("Stock, Sales & Loss Performance"),
        "header_paragraph": _(
            "Understand product performance, inventory health, "
            "sales efficiency, and loss patterns."
        ),

        # KPIs
        "total_products": total_products,
        "total_stock_quantity": total_stock_quantity,
        "low_stock_products": low_stock_products,
        "overstocked_products": overstocked_products,
        "products_with_no_sales": products_with_no_sales,

        # Tables
        "top_products": top_products,
        "worst_products": worst_products,

        # Losses
        "inventory_losses": inventory_losses,
        "audit_losses": audit_losses,

        # Breakdowns
        "sales_by_category": sales_by_category,
        "sales_by_subcategory": sales_by_subcategory,

        # Charts
        "daily_product_sales": list(daily_product_sales),
        "weekly_product_sales": list(weekly_product_sales),
    }

    if request.user.is_platform_admin:
        context["active_page"] = "product_stats_page"

    return render(request, "product/analytics.html", context)


# -------------------------------
# Sale views
# -------------------------------
class SaleListView(BaseListView):
    model = Sale
    template_name = 'generic/index.html'
    partial_parent_directory = 'generic'
    context_object_name = 'objects'
    active_page = 'store_page'
    title = _("Sales")
    subtitle = _("Sales history")
    header_paragraph = _("View recorded sales transactions.")

    def get_queryset(self):
        qs = super().get_queryset()
        store = self.request.GET.get("store")

        if store:
            qs = qs.filter(store__name__icontains=store)
        return qs

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["object_crud_link"] = None
        context["model_update_url"] = None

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
            # For parents, show as "Achats" (Purchases from child perspective)
            context["active_page"] = "card_purchase_page"
            context["model_container"] = "card-purchase-list"
            context["title"] = _("Achats")
            context["subtitle"] = _("Purchases made by your children")
            context["header_paragraph"] = _(
                "View purchases made with your children's cards.")
        elif not self.request.user.is_platform_admin:
            context["active_page"] = "sale_page"

        return context


class SaleDetailView(BaseDetailView):
    model = Sale
    template_name = "sale/detail.html"
    context_object_name = 'sale'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context.update({
            "active_page": "store_page",
            "title": _("Sale Details"),
            "subtitle": _("View sale information"),
            "header_paragraph": _("This page displays sale transaction details."),
        })

        if not self.request.user.is_platform_admin:
            context["active_page"] = "sale_page"

        context["object_crud_link"] = None

        return context


@login_required(login_url='login')
def point_of_sale(request):
    current_card_account = None
    card_account_id = request.GET.get("current_card_account")

    if card_account_id:
        current_card_account = get_object_or_404(
            CardAccount, pk=card_account_id)

    # Fetch all data in a lightweight, ordered way
    product_stocks = ProductStock.objects.select_related('product').filter(
        product__is_active=True
    ).order_by('product__name')
    categories = ProductCategory.objects.all().order_by('name')
    subcategories = ProductSubcategory.objects.all().order_by('name')
    card_accounts = CardAccount.objects.all().order_by('holder_last_name')

    header_paragraph = _(
        "This page allows you to process sales at the point of sale. "
        "Select products, assign card_accounts, confirm quantities, and "
        "complete transactions efficiently while keeping inventory "
        "levels automatically updated."
    )

    context = {
        "model_icon": "fa-solid fa-store",
        "active_page": "store_page",
        "title": _("Point of Sale"),
        "subtitle": _("Create and process sales quickly"),
        "header_paragraph": header_paragraph,
        "product_stocks": product_stocks,
        "categories": categories,
        "subcategories": subcategories,
        "card_accounts": card_accounts,
        "current_card_account": current_card_account,
    }

    if request.user.is_platform_admin:
        context["active_page"] = "pos_page"

    return render(request, 'store/point_of_sale.html', context)


@login_required
@require_POST
def sale_checkout(request):
    """
    Processes a sale:
    - Creates a Sale and SaleItems
    - Vendor is always the logged-in user
    - Stock adjustment happens via post_save signals on SaleItem
    """
    try:
        data = json.loads(request.body)
        card_account_id = data.get("card_account_id")
        items = data.get("items", [])

        if not card_account_id or not items:
            return JsonResponse({"success": False, "message": "Invalid payload"}, status=400)

        card_account = get_object_or_404(CardAccount, pk=card_account_id)

        # Reject if card already has negative balance
        if card_account.balance < 0:
            return JsonResponse({
                "success": False,
                "message": "Cannot create sale: card balance is negative"
            }, status=400)

        validated_items = []
        total = 0

        # -----------------------------
        # STEP 1 — Validate items
        # -----------------------------
        for item in items:
            product_stock = get_object_or_404(
                ProductStock,
                pk=item["product_stock_id"]
            )

            quantity = int(item["quantity"])

            if quantity <= 0:
                return JsonResponse({
                    "success": False,
                    "message": "Invalid quantity"
                }, status=400)

            # Optional stock protection
            if product_stock.quantity < quantity:
                return JsonResponse({
                    "success": False,
                    "message": f"Not enough stock for {product_stock.product.name}"
                }, status=400)

            unit_price = product_stock.effective_price
            line_total = unit_price * quantity

            total += line_total

            validated_items.append({
                "product_stock": product_stock,
                "quantity": quantity,
                "unit_price": unit_price,
                "line_total": line_total
            })

        # -----------------------------
        # STEP 2 — Business rule
        # -----------------------------
        new_balance = card_account.balance - total

        if new_balance < -3000:
            return JsonResponse({
                "success": False,
                "message": "Credit limit exceeded. Maximum allowed negative balance is -3000."
            }, status=400)

        # -----------------------------
        # STEP 3 — Create sale safely
        # -----------------------------
        with transaction.atomic():

            sale = Sale.objects.create(
                card_account=card_account,
                vendor=request.user,
                created_by=request.user,
                total_amount=total
            )

            # -----------------------------
            # STEP 4 — Create items
            # -----------------------------
            for item in validated_items:
                SaleItem.objects.create(
                    sale=sale,
                    product_stock=item["product_stock"],
                    quantity=item["quantity"],
                    unit_price=item["unit_price"],
                    total_price=item["line_total"]
                )

            # -----------------------------
            # STEP 5 — Finalize
            # -----------------------------
            finalize_sale(sale)

        return JsonResponse({
            "success": True,
            "sale_id": sale.id,
            "total": float(total)
        })

    except Exception as e:
        return JsonResponse({
            "success": False,
            "message": str(e)
        }, status=400)


@login_required(login_url="accounts:login")
def sale_analytics(request):
    today = now().date()
    month_start = today.replace(day=1)
    last_7_days = today - timedelta(days=6)
    last_24_hours = now() - timedelta(days=1)

    # -----------------------------
    # CORE KPIs
    # -----------------------------
    total_sales = Sale.objects.count()
    total_revenue = Sale.objects.aggregate(
        total=Sum("total_amount"))["total"] or 0
    today_revenue = Sale.objects.filter(created_at__date=today).aggregate(
        total=Sum("total_amount"))["total"] or 0
    monthly_revenue = Sale.objects.filter(created_at__date__gte=month_start).aggregate(
        total=Sum("total_amount"))["total"] or 0
    last_7_days_revenue = Sale.objects.filter(
        created_at__date__gte=last_7_days).aggregate(total=Sum("total_amount"))["total"] or 0
    last_24h_revenue = Sale.objects.filter(created_at__gte=last_24_hours).aggregate(
        total=Sum("total_amount"))["total"] or 0

    # -----------------------------
    # TOP PRODUCTS
    # -----------------------------
    top_products = (
        SaleItem.objects.values("product_stock__product__name")
        .annotate(quantity=Sum("quantity"), revenue=Sum("total_price"))
        .order_by("-revenue")[:5]
    )

    # -----------------------------
    # SALES BY CATEGORY
    # -----------------------------
    sales_by_category = (
        SaleItem.objects.values(
            "product_stock__product__subcategory__category__name")
        .annotate(quantity=Sum("quantity"), revenue=Sum("total_price"))
        .order_by("-revenue")
    )

    # -----------------------------
    # SALES BY SUBCATEGORY
    # -----------------------------
    sales_by_subcategory = (
        SaleItem.objects.values("product_stock__product__subcategory__name")
        .annotate(
            revenue=Sum("total_price"),
            quantity=Sum("quantity"),
        )
        .order_by("-revenue")
    )

    # -----------------------------
    # TIME SERIES (CHARTS)
    # -----------------------------
    # Daily sales for last 30 days
    daily_sales = (
        Sale.objects.filter(created_at__date__gte=today - timedelta(days=29))
        .annotate(day=TruncDay("created_at"))
        .values("day")
        .annotate(revenue=Sum("total_amount"), sales=Count("id"))
        .order_by("day")
    )

    # Weekly sales (last 7 days)
    weekly_sales = (
        Sale.objects.filter(created_at__date__gte=last_7_days)
        .annotate(day=TruncDay("created_at"))
        .values("day")
        .annotate(revenue=Sum("total_amount"), sales=Count("id"))
        .order_by("day")
    )

    # Last 24h hourly sales
    last_24h_sales = (
        Sale.objects.filter(created_at__gte=last_24_hours)
        .annotate(hour=TruncHour("created_at"))
        .values("hour")
        .annotate(revenue=Sum("total_amount"), sales=Count("id"))
        .order_by("hour")
    )

    # -----------------------------
    # LOSSES (exit movements not tied to sales + audit discrepancies)
    # -----------------------------
    total_losses = (
        InventoryMovement.objects.filter(
            movement_type="loss",
        )
        .aggregate(total=Sum("items__quantity"))["total"] or 0
    )

    context = {
        "active_page": "store_page",
        "model_icon": "fa-solid fa-tag",
        "title": _("Sales Analytics"),
        "subtitle": _("Revenue, Trends & Product Performance"),
        "header_paragraph": _(
            "Analyze detailed sales performance, revenue trends, and best-selling products."
        ),

        # KPIs
        "total_sales": total_sales,
        "total_revenue": total_revenue,
        "today_revenue": today_revenue,
        "monthly_revenue": monthly_revenue,
        "last_7_days_revenue": last_7_days_revenue,
        "last_24h_revenue": last_24h_revenue,
        "total_loss_value": total_losses,

        # Tables
        "top_products": top_products,
        "sales_by_category": sales_by_category,
        "sales_by_subcategory": sales_by_subcategory,

        # Charts
        "daily_sales": list(daily_sales),
        "weekly_sales": list(weekly_sales),
        "last_24h_sales": list(last_24h_sales),
    }

    if request.user.is_platform_admin:
        context["active_page"] = "sale_stats_page"

    return render(request, "sale/analytics.html", context)

# -------------------------------
# Reservation views
# -------------------------------
class ReservationListView(BaseListView):
    model = Reservation
    template_name = 'generic/index.html'
    partial_parent_directory = 'generic'
    context_object_name = 'objects'
    active_page = 'store_page'
    title = _("Reservations")
    subtitle = _("Reservations history")
    header_paragraph = _("View recorded reservations transactions.")

    def get_queryset(self):
        qs = super().get_queryset()
        store = self.request.GET.get("store")

        if store:
            qs = qs.filter(store__name__icontains=store)
        return qs

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["object_crud_link"] = None
        context["model_update_url"] = None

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
            # For parents, show as "Achats" (Purchases from child perspective)
            context["active_page"] = "card_purchase_page"
            context["model_container"] = "card-purchase-list"
            context["title"] = _("Achats")
            context["subtitle"] = _("Purchases made by your children")
            context["header_paragraph"] = _(
                "View purchases made with your children's cards.")
        elif not self.request.user.is_platform_admin:
            context["active_page"] = "reservation_page"

        return context


class ReservationDetailView(BaseDetailView):
    model = Reservation
    template_name = "reservation/detail.html"
    context_object_name = 'reservation'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context.update({
            "active_page": "store_page",
            "title": _("Reservation Details"),
            "subtitle": _("View reservation information"),
            "header_paragraph": _("This page displays reservation transaction details."),
        })

        if not self.request.user.is_platform_admin:
            context["active_page"] = "reservation_page"

        context["object_crud_link"] = None

        return context


@login_required(login_url='login')
def point_of_reservation(request):
    current_card_account = None
    card_account_id = request.GET.get("current_card_account")

    if card_account_id:
        current_card_account = get_object_or_404(
            CardAccount,
            pk=card_account_id
        )

    # Lightweight optimized queries
    product_stocks = ProductStock.objects.select_related(
        'product'
    ).filter(
        product__is_active=True,
        product__is_reservable=True,
    ).order_by('product__name')

    categories = ProductCategory.objects.all().order_by('name')
    subcategories = ProductSubcategory.objects.all().order_by('name')
    card_accounts = CardAccount.objects.all().order_by('holder_last_name')

    header_paragraph = _(
        "This page allows you to create food reservations in advance. "
        "Select meals, assign card accounts, choose reservation times, "
        "and prepare orders efficiently before pickup or service."
    )

    context = {
        "model_icon": "fa-solid fa-calendar-check",
        "active_page": "reservation_page",
        "title": _("Point of Reservation"),
        "subtitle": _("Create and manage food reservations"),
        "header_paragraph": header_paragraph,
        "product_stocks": product_stocks,
        "categories": categories,
        "subcategories": subcategories,
        "card_accounts": card_accounts,
        "current_card_account": current_card_account,
    }

    if request.user.is_platform_admin:
        context["active_page"] = "reservation_page"

    return render(
        request,
        'store/point_of_reservation.html',
        context
    )


@login_required
@require_POST
def reservation_checkout(request):
    """
    Creates a reservation and a linked sale in pending state.
    """

    try:
        data = json.loads(request.body)

        card_account_id = data.get("card_account_id")
        reserved_for = data.get("reserved_for")
        notes = data.get("notes", "")
        items = data.get("items", [])

        if not card_account_id or not reserved_for or not items:
            return JsonResponse({
                "success": False,
                "message": _("Invalid payload")
            }, status=400)

        card_account = get_object_or_404(
            CardAccount,
            pk=card_account_id
        )

        validated_items = []
        total = Decimal("0.00")

        # -----------------------------------
        # STEP 1 — Validate items
        # -----------------------------------
        for item in items:

            product_stock = get_object_or_404(
                ProductStock,
                pk=item["product_stock_id"]
            )

            quantity = int(item["quantity"])

            if quantity <= 0:
                return JsonResponse({
                    "success": False,
                    "message": _("Invalid quantity")
                }, status=400)

            # Optional stock protection
            # if product_stock.quantity < quantity:
            #     return JsonResponse({
            #         "success": False,
            #         "message": _(
            #             f"Not enough stock for {product_stock.product.name}"
            #         )
            #     }, status=400)

            unit_price = product_stock.effective_price
            line_total = unit_price * quantity

            total += line_total

            validated_items.append({
                "product_stock": product_stock,
                "quantity": quantity,
                "unit_price": unit_price,
                "line_total": line_total,
            })

        # -----------------------------------
        # STEP 2 — Business rule
        # -----------------------------------
        new_balance = card_account.balance - total

        if new_balance < -3000:
            return JsonResponse({
                "success": False,
                "message": _(
                    "Credit limit exceeded. "
                    "Maximum allowed negative balance is -3000."
                )
            }, status=400)

        # -----------------------------------
        # STEP 3 — Create reservation safely
        # -----------------------------------
        with transaction.atomic():

            # Create SALE first
            sale = Sale.objects.create(
                card_account=card_account,
                vendor=request.user,
                created_by=request.user,
                total_amount=total,
                status="pending"  # IMPORTANT
            )

            # Create RESERVATION
            reservation = Reservation.objects.create(
                # store=request.current_organization.store,
                card_account=card_account,
                reserved_for=reserved_for,
                notes=notes,
                total_amount=total,
                sale=sale,
                status="pending",
                created_by=request.user,
            )

            # -----------------------------------
            # STEP 4 — Create reservation items
            # -----------------------------------
            for item in validated_items:

                ReservationItem.objects.create(
                    reservation=reservation,
                    product_stock=item["product_stock"],
                    quantity=item["quantity"],
                    unit_price=item["unit_price"],
                    total_price=item["line_total"]
                )

                # OPTIONAL:
                # Also create SaleItems immediately
                SaleItem.objects.create(
                    sale=sale,
                    product_stock=item["product_stock"],
                    quantity=item["quantity"],
                    unit_price=item["unit_price"],
                    total_price=item["line_total"]
                )

        return JsonResponse({
            "success": True,
            "reservation_id": reservation.id,
            "sale_id": sale.id,
            "total": float(total),
            "status": reservation.status
        })

    except Exception as e:
        return JsonResponse({
            "success": False,
            "message": str(e)
        }, status=400)


# -------------------------------
# Purchase views
# -------------------------------
class PurchaseListView(BaseListView):
    model = Purchase
    template_name = 'generic/index.html'
    partial_parent_directory = 'generic'
    context_object_name = 'objects'
    active_page = 'purchase_page'
    title = _("Purchases")
    subtitle = _("Purchase history")
    header_paragraph = _("View recorded purchase transactions.")

    def get_queryset(self):
        qs = super().get_queryset()
        store = self.request.GET.get("store")

        if store:
            qs = qs.filter(store__name__icontains=store)
        return qs

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["object_crud_link"] = None
        context["model_update_url"] = None

        if not self.request.user.is_platform_admin:
            context["active_page"] = "stats_page"

        return context


class PurchaseDetailView(BaseDetailView):
    model = Purchase
    template_name = "purchases/detail.html"
    context_object_name = 'purchase'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context.update({
            "active_page": "purchase_page",
            "title": _("Purchase Details"),
            "subtitle": _("View purchase information"),
            "header_paragraph": _("This page displays purchase transaction details."),
        })

        if not self.request.user.is_platform_admin:
            context["active_page"] = "stats_page"

        return context


@login_required(login_url="accounts:login")
def purchase_analytics(request):
    total_purchases = Purchase.objects.count()

    total_cost = Purchase.objects.aggregate(
        total=models.Sum("total_amount")
    )["total"] or 0

    context = {
        "active_page": "store_page",
        "model_icon": "fa-solid fa-truck",
        "title": _("Purchase Analytics"),
        "header_paragraph": _(
            "Review purchase activity, inventory costs, and supplier transactions."
        ),
        "total_purchases": total_purchases,
        "total_cost": total_cost,
    }

    if request.user.is_platform_admin:
        context["active_page"] = "purchase_stats_page"

    return render(request, "purchase/analytics.html", context)


@login_required(login_url="accounts:login")
def inventory_performance(request):
    today = now().date()
    week_start = today - timedelta(days=6)
    month_start = today.replace(day=1)

    # -------------------------
    # Today totals
    # -------------------------
    today_data = (
        InventoryMovementItem.objects
        .filter(inventory_movement__created_at__date=today)
        .values("inventory_movement__movement_type")
        .annotate(total=Sum("quantity"))
    )

    today_entries = sum(
        i["total"] for i in today_data if i["inventory_movement__movement_type"] == "entry"
    ) or 0

    today_exits = sum(
        i["total"] for i in today_data if i["inventory_movement__movement_type"] == "exit"
    ) or 0

    # -------------------------
    # Weekly trend (last 7 days)
    # -------------------------
    weekly_data = (
        InventoryMovementItem.objects
        .filter(inventory_movement__created_at__date__gte=week_start)
        .annotate(day=TruncDate("inventory_movement__created_at"))
        .values("day", "inventory_movement__movement_type")
        .annotate(total=Sum("quantity"))
        .order_by("day")
    )

    weekly_labels = []
    weekly_entries = []
    weekly_exits = []

    for i in range(7):
        day = week_start + timedelta(days=i)
        weekly_labels.append(day.strftime("%d %b"))

        entry_qty = sum(
            d["total"] for d in weekly_data
            if d["day"] == day and d["inventory_movement__movement_type"] == "entry"
        ) or 0

        exit_qty = sum(
            d["total"] for d in weekly_data
            if d["day"] == day and d["inventory_movement__movement_type"] == "exit"
        ) or 0

        weekly_entries.append(entry_qty)
        weekly_exits.append(exit_qty)

    # -------------------------
    # Monthly totals
    # -------------------------
    monthly_data = (
        InventoryMovementItem.objects
        .filter(inventory_movement__created_at__date__gte=month_start)
        .values("inventory_movement__movement_type")
        .annotate(total=Sum("quantity"))
    )

    monthly_entries = sum(
        i["total"] for i in monthly_data if i["inventory_movement__movement_type"] == "entry"
    ) or 0

    monthly_exits = sum(
        i["total"] for i in monthly_data if i["inventory_movement__movement_type"] == "exit"
    ) or 0

    context = {
        "active_page": "inventory_analytics",
        "title": _("Inventory Performance"),
        "header_paragraph": _("Track inventory entries and exits over time."),

        "today_entries": today_entries,
        "today_exits": today_exits,
        "monthly_entries": monthly_entries,
        "monthly_exits": monthly_exits,

        "weekly_labels": weekly_labels,
        "weekly_entries": weekly_entries,
        "weekly_exits": weekly_exits,
    }

    return render(request, "inventory/performance.html", context)


# -------------------------------
# Inventory Movement views
# -------------------------------
class InventoryMovementListView(BaseListView):
    model = InventoryMovement
    template_name = 'generic/index.html'
    partial_parent_directory = 'generic'
    context_object_name = 'objects'
    active_page = 'store_page'
    title = _("Inventory Movements")
    subtitle = _("Movement history (entries & exits)")
    header_paragraph = _("View all recorded stock movements for products.")

    def get_queryset(self):
        qs = super().get_queryset()
        store = self.request.GET.get("store")
        movement_type = self.request.GET.get("movement_type")

        if store:
            qs = qs.filter(store__name__icontains=store)
        if movement_type in ["entry", "exit"]:
            qs = qs.filter(movement_type=movement_type)
        return qs

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["object_crud_via_htmx"] = False

        if not self.request.user.is_platform_admin:
            context["active_page"] = "inventory_movement_page"

        return context


class InventoryMovementDetailView(BaseDetailView):
    model = InventoryMovement
    template_name = "inventory/movement/detail.html"
    context_object_name = 'inventory_movement'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context.update({
            "active_page": "store_page",
            "title": _("Inventory Movement Details"),
            "subtitle": _("View stock movement information"),
            "header_paragraph": _("This page displays detailed information about the stock movement."),
        })

        if not self.request.user.is_platform_admin:
            context["active_page"] = "inventory_movement_page"

        return context


class InventoryMovementUpsertView(BaseParentChildFormView):

    model = InventoryMovement
    form_class = InventoryMovementForm
    formset_class = InventoryMovementItemFormSet
    template_name = "generic/parent_child_form.html"

    title_create = _("Create Stock Movement")
    subtitle_create = _("Add or remove stock from multiple products at once.")
    title_update = _("Edit Stock Movement")
    subtitle_update = _("Modify the items included in this movement.")

    active_page = "store_page"
    header_paragraph = _(
        "Use this form to adjust stock quantities for one or more products."
    )

    success_url_name = "store:inventory-movement-detail"

    # ---------------------------
    # Pass organization to formset
    # ---------------------------
    def get_initial_formset_kwargs(self, request):
        return {
            "organization": request.user.profile.current_organization
        }

    # ---------------------------
    # Set parent fields
    # ---------------------------
    def set_parent_fields(self, request, parent_obj, is_create: bool):
        parent_obj.user = request.user
        parent_obj.organization = request.user.profile.current_organization
        return parent_obj

    # ---------------------------
    # Set child fields
    # ---------------------------
    def set_child_fields(self, request, child_obj, parent_obj, is_create: bool):
        child_obj.inventory_movement = parent_obj
        return child_obj


@login_required(login_url="accounts:login")
def inventory_movement_analytics(request):
    organization = request.user.profile.current_organization
    today = now()
    last_24h = today - timedelta(hours=24)
    last_7_days = today - timedelta(days=6)
    last_30_days = today - timedelta(days=29)

    movements = InventoryMovementItem.objects.filter(
        inventory_movement__organization=organization,
    ).select_related("inventory_movement")

    # --------------------------------------------------
    # KPI TOTALS
    # --------------------------------------------------
    totals = movements.aggregate(
        total_entries=Sum(
            Case(
                When(inventory_movement__movement_type="entry", then="quantity"),
                default=0,
                output_field=IntegerField(),
            )
        ),
        total_exits=Sum(
            Case(
                When(inventory_movement__movement_type="exit", then="quantity"),
                default=0,
                output_field=IntegerField(),
            )
        ),
    )

    # --------------------------------------------------
    # LAST 24 HOURS (HOURLY)
    # --------------------------------------------------
    hourly = (
        movements.filter(inventory_movement__created_at__gte=last_24h)
        .annotate(hour=TruncHour("inventory_movement__created_at"))
        .values("hour")
        .annotate(
            entries=Sum(
                Case(
                    When(inventory_movement__movement_type="entry", then="quantity"),
                    default=0,
                    output_field=IntegerField(),
                )
            ),
            exits=Sum(
                Case(
                    When(inventory_movement__movement_type="exit", then="quantity"),
                    default=0,
                    output_field=IntegerField(),
                )
            ),
        )
        .order_by("hour")
    )

    # --------------------------------------------------
    # LAST 7 DAYS (DAILY)
    # --------------------------------------------------
    weekly = (
        movements.filter(
            inventory_movement__created_at__date__gte=last_7_days.date())
        .annotate(day=TruncDay("inventory_movement__created_at"))
        .values("day")
        .annotate(
            entries=Sum(
                Case(
                    When(inventory_movement__movement_type="entry", then="quantity"),
                    default=0,
                    output_field=IntegerField(),
                )
            ),
            exits=Sum(
                Case(
                    When(inventory_movement__movement_type="exit", then="quantity"),
                    default=0,
                    output_field=IntegerField(),
                )
            ),
        )
        .order_by("day")
    )

    # --------------------------------------------------
    # LAST 30 DAYS (DAILY)
    # --------------------------------------------------
    monthly = (
        movements.filter(
            inventory_movement__created_at__date__gte=last_30_days.date())
        .annotate(day=TruncDay("inventory_movement__created_at"))
        .values("day")
        .annotate(
            entries=Sum(
                Case(
                    When(inventory_movement__movement_type="entry", then="quantity"),
                    default=0,
                    output_field=IntegerField(),
                )
            ),
            exits=Sum(
                Case(
                    When(inventory_movement__movement_type="exit", then="quantity"),
                    default=0,
                    output_field=IntegerField(),
                )
            ),
        )
        .order_by("day")
    )

    context = {
        "active_page": "inventory_page",
        "model_icon": "fa-solid fa-warehouse",
        "title": _("Inventory Performance"),
        "subtitle": _("Stock Entries vs Exits Over Time"),

        # KPIs
        "total_entries": totals["total_entries"] or 0,
        "total_exits": totals["total_exits"] or 0,

        # Charts
        "hourly_movements": list(hourly),
        "weekly_movements": list(weekly),
        "monthly_movements": list(monthly),
    }

    if request.user.is_platform_admin:
        context["active_page"] = "inventory_stats_page"

    return render(request, "inventory/movement/analytics.html", context)


# -------------------------------
# Inventory Audit views
# -------------------------------
class InventoryAuditListView(BaseListView):
    model = InventoryAudit
    template_name = 'generic/index.html'
    partial_parent_directory = 'generic'
    context_object_name = 'objects'
    active_page = 'store_page'
    title = _("Inventory Audits")
    subtitle = _("Audit sessions")
    header_paragraph = _("View inventory audit sessions.")

    def get_queryset(self):
        qs = super().get_queryset()
        status = self.request.GET.get("status")

        if status:
            qs = qs.filter(status=status)
        return qs

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["object_crud_via_htmx"] = False

        if not self.request.user.is_platform_admin:
            context["active_page"] = "inventory_audit_page"

        return context


class InventoryAuditDetailView(BaseDetailView):
    model = InventoryAudit
    template_name = "inventory/audit/detail.html"
    context_object_name = 'inventory_audit'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context.update({
            "active_page": "store_page",
            "title": _("Inventory Audit Details"),
            "subtitle": _("View audit session"),
            "header_paragraph": _("This page displays inventory audit information."),
        })

        if not self.request.user.is_platform_admin:
            context["active_page"] = "inventory_audit_page"

        return context


class InventoryAuditUpsertView(BaseParentChildFormView):
    model = InventoryAudit
    form_class = InventoryAuditForm
    formset_class = InventoryAuditItemFormSet
    template_name = "generic/parent_child_form.html"

    title_create = "Create Inventory Audit"
    subtitle_create = "Conduct an inventory audit and record stock quantities."
    title_update = "Edit Inventory Audit"
    subtitle_update = "Modify the details of an existing inventory audit."

    active_page = "store_page"
    header_paragraph = (
        "Use this form to review and audit the stock quantities "
        "for one or more products in your inventory."
    )

    success_url_name = "store:inventory-audit-detail"

    can_add_item = False  # CRITICAL

    # ---------------------------
    # Pass organization to formset
    # ---------------------------
    def get_initial_formset_kwargs(self, request):
        return {
            "organization": request.user.profile.current_organization
        }

    # ---------------------------
    # Set parent fields
    # ---------------------------
    def set_parent_fields(self, request, parent_obj, is_create: bool):
        parent_obj.user = request.user
        parent_obj.organization = request.user.profile.current_organization
        return parent_obj

    # ---------------------------
    # Set child fields
    # ---------------------------
    def set_child_fields(self, request, child_obj, parent_obj, is_create: bool):
        child_obj.inventory_audit = parent_obj
        return child_obj


@login_required(login_url="accounts:login")
def inventory_audit_analytics(request):
    today = now().date()
    month_start = today.replace(day=1)

    # -------------------------
    # Audit counts
    # -------------------------
    total_audits = InventoryAudit.objects.count()

    audits_by_status = (
        InventoryAudit.objects
        .values("status")
        .annotate(total=Count("id"))
    )

    audits_this_month = InventoryAudit.objects.filter(
        created_at__date__gte=month_start
    ).count()

    # -------------------------
    # Discrepancy stats
    # -------------------------
    audits_with_discrepancies = (
        InventoryAudit.objects
        .exclude(items__discrepancy=0)
        .distinct()
        .count()
    )

    discrepancy_totals = InventoryAuditItem.objects.aggregate(
        total_discrepancy=Sum(Abs("discrepancy")),
        total_expected=Sum("quantity_expected"),
        total_found=Sum("quantity_found"),
    )

    # -------------------------
    # Last audits discrepancy trend
    # -------------------------
    recent_audits = (
        InventoryAudit.objects
        .order_by("-created_at")[:7]
        .prefetch_related("items")
    )

    audit_labels = []
    audit_discrepancies = []

    for audit in reversed(recent_audits):
        total_disc = audit.items.aggregate(
            total=Sum(Abs("discrepancy"))
        )["total"] or 0

        audit_labels.append(
            audit.stock_snapshot_at.strftime("%d %b %H:%M")
        )
        audit_discrepancies.append(total_disc)

    context = {
        "active_page": "inventory_audit_analytics",
        "title": _("Inventory Audit Analytics"),
        "header_paragraph": _("Monitor audit progress, discrepancies, and stock accuracy."),

        "total_audits": total_audits,
        "audits_this_month": audits_this_month,
        "audits_with_discrepancies": audits_with_discrepancies,

        "audits_by_status": audits_by_status,

        "total_expected": discrepancy_totals["total_expected"] or 0,
        "total_found": discrepancy_totals["total_found"] or 0,
        "total_discrepancy": discrepancy_totals["total_discrepancy"] or 0,

        "audit_labels": audit_labels,
        "audit_discrepancies": audit_discrepancies,
    }

    return render(request, "inventory/audit/analytics.html", context)


# -------------------------------
# Cash Closing views
# -------------------------------
class CashClosingListView(BaseListView):
    model = CashClosing
    template_name = "generic/index.html"
    partial_parent_directory = "generic"
    context_object_name = "objects"
    active_page = "store_page"

    title = _("Cash Closings")
    subtitle = _("End-of-day cash counts")
    header_paragraph = _("View and manage daily cash closing sessions.")

    def get_queryset(self):
        qs = super().get_queryset()

        if not self.request.user.is_platform_admin:
            return qs

        return qs.filter(
            organization=self.request.user.profile.current_organization
        )

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["object_crud_via_htmx"] = False

        if not self.request.user.is_platform_admin:
            context["active_page"] = "cash_closing_page"

        return context


class CashClosingDetailView(BaseDetailView):
    model = CashClosing
    template_name = "cash_closing/detail.html"
    context_object_name = "cash_closing"

    def get_object(self, queryset=None):
        obj = super().get_object(queryset)

        # Recalculate balance_counted and difference on every view
        total_counted = obj.items.aggregate(
            total=Sum(F("denomination") * F("count"))
        )["total"] or 0

        if obj.balance_counted != total_counted or obj.difference != (total_counted - obj.balance_expected):
            obj.balance_counted = total_counted
            obj.difference = total_counted - (obj.balance_expected or 0)
            obj.save(update_fields=["balance_counted", "difference"])

        return obj

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)

        context.update({
            "active_page": "store_page",
            "title": _("Cash Closing Details"),
            "subtitle": _("View closing session"),
            "header_paragraph": _("This page displays detailed denomination counts."),
        })

        if not self.request.user.is_platform_admin:
            context["active_page"] = "cash_closing_page"

        return context


class CashClosingUpsertView(BaseParentChildFormView):
    model = CashClosing
    form_class = CashClosingForm
    formset_class = CashClosingItemFormSet
    template_name = "generic/parent_child_form.html"

    title_create = "Create Cash Closing"
    subtitle_create = "Record end-of-day denomination counts."
    title_update = "Edit Cash Closing"
    subtitle_update = "Modify an existing cash closing."

    active_page = "store_page"
    header_paragraph = (
        "Use this form to count and validate all denominations "
        "before finalizing the daily cash closing."
    )

    success_url_name = "store:cash-closing-detail"
    can_add_item = False  # one row per denomination only

    # ---------------------------
    # Set parent fields
    # ---------------------------
    def set_parent_fields(self, request, parent_obj, is_create: bool):
        parent_obj.organization = request.user.profile.current_organization
        parent_obj.initiator = request.user

        closing_day = parent_obj.closing_date
        start_day = timezone.make_aware(
            datetime.combine(closing_day, time.min))
        end_day = timezone.make_aware(datetime.combine(closing_day, time.max))

        total_cash_recharges = (
            CardRecharge.objects.filter(
                payment_method=CardRecharge.PaymentMethod.CASH,
                status="completed",
                card_account__organization=parent_obj.organization,
                created_at__range=(start_day, end_day),
            ).aggregate(total=Sum("amount"))["total"] or 0
        )

        parent_obj.balance_expected = total_cash_recharges
        return parent_obj

    # ---------------------------
    # Set child fields
    # ---------------------------
    def set_child_fields(self, request, child_obj, parent_obj, is_create: bool):
        child_obj.cash_closing = parent_obj
        return child_obj

    # ---------------------------
    # Override form_valid to update totals after children saved
    # ---------------------------
    def form_valid(self, form, formset):
        # Save parent first
        self.object = form.save(commit=False)
        self.set_parent_fields(self.request, self.object,
                               is_create=not self.object.pk)
        self.object.save()

        # Save all child forms
        formset.instance = self.object
        formset.save()

        # Recalculate balance_counted and difference now that children exist
        total_counted = self.object.items.aggregate(
            total=Sum(F("denomination") * F("count"))
        )["total"] or 0

        print("goooooooooo")
        self.object.balance_counted = total_counted
        self.object.difference = total_counted - self.object.balance_expected
        self.object.save(update_fields=["balance_counted", "difference"])

        return super().form_valid(form, formset)


@login_required(login_url="accounts:login")
def cash_closing_analytics(request):
    today = now().date()
    month_start = today.replace(day=1)

    org = request.user.profile.current_organization

    qs = CashClosing.objects.filter(organization=org)

    total_closings = qs.count()

    closings_this_month = qs.filter(
        closing_gate__date__gte=month_start
    ).count()

    total_difference = qs.aggregate(
        total_diff=Sum("difference")
    )["total_diff"] or 0

    total_expected = qs.aggregate(
        total_exp=Sum("balance_expected")
    )["total_exp"] or 0

    total_counted = qs.aggregate(
        total_cnt=Sum("balance_counted")
    )["total_cnt"] or 0

    # Last 7 closings trend
    recent = qs.order_by("-closing_date")[:7]

    labels = []
    differences = []

    for closing in reversed(recent):
        labels.append(closing.closing_date)
        differences.append(closing.difference)

    context = {
        "active_page": "cash_closing_analytics",
        "title": _("Cash Closing Analytics"),
        "header_paragraph": _("Monitor daily cash balancing performance."),

        "total_closings": total_closings,
        "closings_this_month": closings_this_month,
        "total_difference": total_difference,
        "total_expected": total_expected,
        "total_counted": total_counted,

        "labels": labels,
        "differences": differences,
    }

    return render(request, "cash/closing/analytics.html", context)
