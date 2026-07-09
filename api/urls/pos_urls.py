from django.urls import path
from api.views.pos_views import (
    ProductStockListView,
    CardByQrView,
    CheckoutView,
    SaleListView,
    SaleDeleteView,
    SaleCancelView,
    PosSalesStatsView,
    SupervisorStatsView,
    UpdateSaleView,
)

urlpatterns = [
    path('products/', ProductStockListView.as_view(), name='pos-products'),
    path('card-by-qr/', CardByQrView.as_view(), name='pos-card-by-qr'),
    path('checkout/', CheckoutView.as_view(), name='pos-checkout'),
    path('sales/', SaleListView.as_view(), name='pos-sales'),
    path('sales/<uuid:sale_id>/', SaleDeleteView.as_view(), name='sale-delete'),
    path('sales/<uuid:sale_id>/update/', UpdateSaleView.as_view(), name='sale-update'),
    path('sales/<uuid:sale_id>/cancel/', SaleCancelView.as_view(), name='sale-cancel'),
    path('stats/', PosSalesStatsView.as_view(), name='pos-stats'),
    path('supervisor-stats/', SupervisorStatsView.as_view(), name='supervisor-stats'),
]
