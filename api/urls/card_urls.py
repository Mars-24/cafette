from django.urls import path

from api.views.card_views import (
    CardDailyLimitView,
    CardStatsView,
    CardBatchExportView,
    CardRotateAndExportView,
    CardExportRotatedView,
)

urlpatterns = [
    path('stats/', CardStatsView.as_view(), name='card-stats'),
    path('export/', CardBatchExportView.as_view(), name='card-batch-export'),
    path('rotate-and-export/', CardRotateAndExportView.as_view(), name='card-rotate-and-export'),
    path('export-rotated/', CardExportRotatedView.as_view(), name='card-export-rotated'),
    path('<uuid:card_id>/daily-limit/', CardDailyLimitView.as_view(), name='card-daily-limit'),
]
