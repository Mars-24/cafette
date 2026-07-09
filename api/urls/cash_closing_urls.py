from django.urls import path
from api.views.cash_closing_views import (
    CashClosingDetailView,
    CashClosingExpectedBalanceView,
    CashClosingListView,
)


urlpatterns = [
    path('', CashClosingListView.as_view(), name='cash-closing-list'),
    path('<uuid:pk>/', CashClosingDetailView.as_view(), name='cash-closing-detail'),
    path('expected-balance/',
         CashClosingExpectedBalanceView.as_view(),
         name='cash-closing-expected-balance'),
]
