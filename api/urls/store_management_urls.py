from django.urls import path
from api.views.store_management_views import (
    StoreListCreateView, StoreDetailView,
    ProductListCreateView, ProductDetailView, ProductToggleActiveView,
    ProductStockUpdateView,
    ProductCategoryListCreateView, ProductSubcategoryListCreateView,
    ReservationListCreateView, ReservationDetailView,
    ReservationValidateView, ReservationCancelView,
)

urlpatterns = [
    # Stores
    path('stores/', StoreListCreateView.as_view(), name='store-list-create'),
    path('stores/<uuid:pk>/', StoreDetailView.as_view(), name='store-detail'),
    # Products
    path('products/', ProductListCreateView.as_view(), name='product-list-create'),
    path('products/<uuid:pk>/', ProductDetailView.as_view(), name='product-detail'),
    path('products/<uuid:pk>/toggle-active/', ProductToggleActiveView.as_view(), name='product-toggle-active'),
    # Stock
    path('stock/<uuid:pk>/', ProductStockUpdateView.as_view(), name='stock-update'),
    # Categories
    path('categories/', ProductCategoryListCreateView.as_view(), name='category-list-create'),
    path('subcategories/', ProductSubcategoryListCreateView.as_view(), name='subcategory-list-create'),
    # Reservations
    path('reservations/', ReservationListCreateView.as_view(), name='reservation-list-create'),
    path('reservations/<uuid:pk>/', ReservationDetailView.as_view(), name='reservation-detail'),
    path('reservations/<uuid:pk>/validate/', ReservationValidateView.as_view(), name='reservation-validate'),
    path('reservations/<uuid:pk>/cancel/', ReservationCancelView.as_view(), name='reservation-cancel'),
]
