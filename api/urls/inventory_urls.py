from django.urls import path
from api.views.inventory_views import (
    InventoryMovementListView,
    InventoryAuditListView,
    InventoryAuditValidateView,
)

urlpatterns = [
    path('movements/', InventoryMovementListView.as_view(), name='inventory-movements'),
    path('audits/', InventoryAuditListView.as_view(), name='inventory-audits'),
    path('audits/<uuid:pk>/validate/', InventoryAuditValidateView.as_view(), name='inventory-audit-validate'),
]
