from django.urls import path, include

app_name = 'api'

urlpatterns = [
    path('admin/', include('api.urls.admin_urls')),
    path('auth/', include('api.urls.auth_urls')),
    path('me/', include('api.urls.cardholder_urls')),
    path('cards/', include('api.urls.card_urls')),
    path('pos/', include('api.urls.pos_urls')),
    path('public/', include('api.urls.public_urls')),
    path('recharges/', include('api.urls.recharge_urls')),
    path('inventory/', include('api.urls.inventory_urls')),
    path('management/', include('api.urls.store_management_urls')),
    path('cash-closing/', include('api.urls.cash_closing_urls')),
    path('contact/', include('api.urls.contact_urls')),
]
