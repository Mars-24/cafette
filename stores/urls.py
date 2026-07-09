from django.urls import path
from .views import *

app_name = "store"

urlpatterns = [
    path("dashboard/", store_dashboard, name="store-dashboard"),
    path("report/", store_reports, name="store-reports"),
    path("analytics/", store_analytics, name="store-analytics"),
    path("point-of-sale/", point_of_sale, name="point-of-sale"),
    path("point-of-reservation/", point_of_reservation, name="point-of-reservation"),
    path("profit-and-loss-reports", point_of_sale, name="profit-and-loss-reports"),

    # Store URLs
    path('store/list/', StoreListView.as_view(), name='store-list'),
    path('store/create/', StoreCreateView.as_view(), name='store-create'),
    path('store/<uuid:pk>/detail/', StoreDetailView.as_view(), name='store-detail'),
    path('store/<uuid:pk>/update/', StoreUpdateView.as_view(), name='store-update'),
    path("store/analytics/", store_analytics, name="store-analytics"),
    
    # Product Category URLs
    path("product/menu/", products_menu, name="products-menu"),
    path('product-category/list/', ProductCategoryListView.as_view(), name='product-category-list'),
    path('product-category/create/', ProductCategoryCreateView.as_view(), name='product-category-create'),
    path('product-category/<uuid:pk>/detail/', ProductCategoryDetailView.as_view(), name='product-category-detail'),
    path('product-category/<uuid:pk>/update/', ProductCategoryUpdateView.as_view(), name='product-category-update'),
    path("product-category/analytics/", category_analytics, name="product-category-analytics"),

    # Product Subcategory URLs
    path('product-subcategory/list/', ProductSubcategoryListView.as_view(), name='product-subcategory-list'),
    path('product-subcategory/create/', ProductSubcategoryCreateView.as_view(), name='product-subcategory-create'),
    path('product-subcategory/<uuid:pk>/detail/', ProductSubcategoryDetailView.as_view(), name='product-subcategory-detail'),
    path('product-subcategory/<uuid:pk>/update/', ProductSubcategoryUpdateView.as_view(), name='product-subcategory-update'),
    path("product-subcategory/analytics/", subcategory_analytics, name="product-subcategory-analytics"),

    # Product URLs
    path('product/list/', ProductListView.as_view(), name='product-list'),
    path('product/create/', ProductCreateView.as_view(), name='product-create'),
    path('product/<uuid:pk>/detail/', ProductDetailView.as_view(), name='product-detail'),
    path('product/<uuid:pk>/update/', ProductUpdateView.as_view(), name='product-update'),
    path("product/analytics/", product_analytics, name="product-analytics"),
    
    # ProductStock URLs
    path('product-stock/list/', ProductStockListView.as_view(), name='product-stock-list'),
    path('product-stock/<uuid:pk>/detail/', ProductStockDetailView.as_view(), name='product-stock-detail'),
    path('product-stock/<uuid:pk>/update/', ProductStockUpdateView.as_view(), name='product-stock-update'),
    path("product-stock/analytics/", product_analytics, name="product-stock-analytics"),
    
    # Sale URLs
    path('sale/list/', SaleListView.as_view(), name='sale-list'),
    path("sale/checkout/", sale_checkout, name="sale-checkout"),
    path('sale/<uuid:pk>/detail/', SaleDetailView.as_view(), name='sale-detail'),
    path("sale/analytics/", sale_analytics, name="sale-analytics"),
    
    # Reservation URLs
    path('reservation/list/', ReservationListView.as_view(), name='reservation-list'),
    path("reservation/checkout/", reservation_checkout, name="reservation-checkout"),
    path('reservation/<uuid:pk>/detail/', ReservationDetailView.as_view(), name='reservation-detail'),
    
    # Purchase URLs
    path('purchase/list/', PurchaseListView.as_view(), name='purchase-list'),
    path('purchase/<uuid:pk>/detail/', PurchaseDetailView.as_view(), name='purchase-detail'),
    path("purchase/analytics/", purchase_analytics, name="purchase-analytics"),

    # Inventory URLs ------------------------------------------
    path("inventory-performance/", inventory_performance, name="inventory-performance"),
    
    # Inventory Movement
    path('inventory-movement/list/', InventoryMovementListView.as_view(), name='inventory-movement-list'),
    path('inventory-movement/<uuid:pk>/detail/', InventoryMovementDetailView.as_view(), name='inventory-movement-detail'),
    path("inventory-movement/create/", InventoryMovementUpsertView.as_view(), name="inventory-movement-create"),
    path("inventory-movement/<uuid:pk>/update/", InventoryMovementUpsertView.as_view(), name="inventory-movement-update"),
    path("inventory-movement/analytics/", inventory_movement_analytics, name="inventory-movement-analytics"),

    # Inventory Audit
    path('inventory-audit/list/', InventoryAuditListView.as_view(), name='inventory-audit-list'),
    path('inventory-audit/<uuid:pk>/detail/', InventoryAuditDetailView.as_view(), name='inventory-audit-detail'),
    path("inventory-audit/create/", InventoryAuditUpsertView.as_view(), name="inventory-audit-create"),
    path("inventory-audit/<uuid:pk>/update/", InventoryAuditUpsertView.as_view(), name="inventory-audit-update"),
    path("inventory-audit/analytics/", inventory_audit_analytics, name="inventory-audit-analytics"),

    # Cash Closing
    path('cash-closing/list/', CashClosingListView.as_view(), name='cash-closing-list'),
    path('cash-closing/<uuid:pk>/detail/', CashClosingDetailView.as_view(), name='cash-closing-detail'),
    path("cash-closing/create/", CashClosingUpsertView.as_view(), name="cash-closing-create"),
    path("cash-closing/<uuid:pk>/update/", CashClosingUpsertView.as_view(), name="cash-closing-update"),
    path("cash-closing/analytics/", cash_closing_analytics, name="cash-closing-analytics"),
    
]
