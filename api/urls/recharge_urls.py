from django.urls import path
from api.views.recharge_views import (
    CardRechargeListView,
    CardRechargeCreateView,
    CardRechargeUpdateView,
    CardRechargeCancelView,
    CardRechargeMobilePaymentView,
    CardRechargeStatusView,
    CardSearchView,
)

urlpatterns = [
    path('', CardRechargeListView.as_view(), name='rechargeur-recharges'),
    path('create/', CardRechargeCreateView.as_view(), name='rechargeur-recharges-create'),
    path(
        '<uuid:recharge_id>/update/',
        CardRechargeUpdateView.as_view(),
        name='rechargeur-recharges-update',
    ),
    path(
        '<uuid:recharge_id>/cancel/',
        CardRechargeCancelView.as_view(),
        name='rechargeur-recharges-cancel',
    ),
    path('card-search/', CardSearchView.as_view(), name='rechargeur-card-search'),
    path('mobile-payment/', CardRechargeMobilePaymentView.as_view(), name='rechargeur-recharges-mobile-payment'),
    path('status/<str:identifier>/', CardRechargeStatusView.as_view(), name='rechargeur-recharges-status'),
]
