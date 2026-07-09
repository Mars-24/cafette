from django.urls import path
from .views import *

urlpatterns = [
    path('', staff_dashboard, name='staff-dashboard'),
    path('reports/', staff_dashboard, name='staff-reports'),
    path('analytics/', staff_dashboard, name='staff-analytics'),

    # StaffProfile URLs
    path('staff-profile/list/', StaffProfileListView.as_view(), name='staff-profile-list'),
    path('staff-profile/create/', StaffProfileCreateView.as_view(), name='staff-profile-create'),
    path('staff-profile/<uuid:pk>/detail/', StaffProfileDetailView.as_view(), name='staff-profile-detail'),
    path('staff-profile/<uuid:pk>/update/', StaffProfileUpdateView.as_view(), name='staff-profile-update'),
    
    ]
