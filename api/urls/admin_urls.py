"""URLs CRUD admin pour les 8 modules de gestion utilisateurs."""
from django.urls import path

from api.views.admin_views import (
    FamilyListCreateView, FamilyDetailView,
    ParentListCreateView, ParentDetailView,
    StudentListCreateView, StudentDetailView,
    ClassroomListCreateView, ClassroomDetailView,
    EmployeeListCreateView, EmployeeDetailView,
    CardAccountAdminListView, CardAccountAdminDetailView, CardAccountToggleActiveView,
    CardAccountStatsView,
    CardAccountRotateQrView,
    CardAccountRegenerateFileView,
    CardAccountExportFileView,
    VendorListCreateView, VendorDetailView,
    CashierListCreateView, CashierDetailView,
    SupervisorListCreateView, SupervisorDetailView,
    AdminDashboardStatsView,
    AdminCashierRechargeStatsView,
    AdminSalesStatsView,
    AdminCashierOptionsView,
)

urlpatterns = [
    # Dashboard stats
    path('stats/', AdminDashboardStatsView.as_view(), name='admin-stats'),
    path('cashier-recharges/', AdminCashierRechargeStatsView.as_view(), name='admin-cashier-recharges'),
    path('cashier-sales/', AdminSalesStatsView.as_view(), name='admin-cashier-sales'),
    path('cashier-options/', AdminCashierOptionsView.as_view(), name='admin-cashier-options'),

    # Familles
    path('families/', FamilyListCreateView.as_view(), name='admin-families'),
    path('families/<uuid:pk>/', FamilyDetailView.as_view(), name='admin-family-detail'),

    # Parents
    path('parents/', ParentListCreateView.as_view(), name='admin-parents'),
    path('parents/<uuid:pk>/', ParentDetailView.as_view(), name='admin-parent-detail'),

    # Étudiants
    path('students/', StudentListCreateView.as_view(), name='admin-students'),
    path('students/<uuid:pk>/', StudentDetailView.as_view(), name='admin-student-detail'),

    # Salles de classe
    path('classrooms/', ClassroomListCreateView.as_view(), name='admin-classrooms'),
    path('classrooms/<uuid:pk>/', ClassroomDetailView.as_view(), name='admin-classroom-detail'),

    # Employés
    path('employees/', EmployeeListCreateView.as_view(), name='admin-employees'),
    path('employees/<uuid:pk>/', EmployeeDetailView.as_view(), name='admin-employee-detail'),

    # Cartes
    path('cards/', CardAccountAdminListView.as_view(), name='admin-cards'),
    path('cards/<uuid:pk>/', CardAccountAdminDetailView.as_view(), name='admin-card-detail'),
    path('cards/<uuid:pk>/toggle-active/', CardAccountToggleActiveView.as_view(), name='admin-card-toggle'),
    path('cards/<uuid:pk>/stats/', CardAccountStatsView.as_view(), name='admin-card-stats'),
    path('cards/<uuid:pk>/rotate-qr/', CardAccountRotateQrView.as_view(), name='admin-card-rotate-qr'),
    path('cards/<uuid:pk>/regenerate-file/', CardAccountRegenerateFileView.as_view(), name='admin-card-regenerate-file'),
    path('cards/<uuid:pk>/export-file/', CardAccountExportFileView.as_view(), name='admin-card-export-file'),

    # Vendeurs
    path('vendors/', VendorListCreateView.as_view(), name='admin-vendors'),
    path('vendors/<uuid:pk>/', VendorDetailView.as_view(), name='admin-vendor-detail'),

    # Caissiers
    path('cashiers/', CashierListCreateView.as_view(), name='admin-cashiers'),
    path('cashiers/<uuid:pk>/', CashierDetailView.as_view(), name='admin-cashier-detail'),

    # Superviseurs
    path('supervisors/', SupervisorListCreateView.as_view(), name='admin-supervisors'),
    path('supervisors/<uuid:pk>/', SupervisorDetailView.as_view(), name='admin-supervisor-detail'),
]
