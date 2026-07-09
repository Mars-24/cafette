from django.urls import path
from .views import *

urlpatterns = [
    path('dashboard/', organization_dashboard, name='organization-dashboard'),
    path('parent/dashboard/', parent_dashboard, name='parent-dashboard'),
    path('cardholder/dashboard/', cardholder_dashboard, name='cardholder-dashboard'),
    path('parent/debug/', parent_debug, name='parent-debug'),
    path('reports/', organization_dashboard, name='organization-reports'),
    path('analytics/', organization_dashboard, name='organization-analytics'),
    path('client-analytics/', client_analytics, name='client-analytics'),
    path('user-account/<str:identifier>/password/reset/', reset_user_password_view, name='user-account-password-reset'),
        
    # Organization URLs
    path('organization/list/', OrganizationListView.as_view(), name='organization-list'),
    path('organization/create/', OrganizationCreateView.as_view(), name='organization-create'),
    path('organization/<uuid:pk>/detail/', OrganizationDetailView.as_view(), name='organization-detail'),
    path('organization/<uuid:pk>/update/', OrganizationUpdateView.as_view(), name='organization-update'),
    path('organization/<uuid:pk>/switch/', switch_organization, name='organization-switch'),
    
    # Family URLs
    path('family/list/', FamilyListView.as_view(), name='family-list'),
    path('family/create/', FamilyCreateView.as_view(), name='family-create'),
    path('family/<uuid:pk>/detail/', FamilyDetailView.as_view(), name='family-detail'),
    path('family/<uuid:pk>/update/', FamilyUpdateView.as_view(), name='family-update'),
    path('synchronize-families/', synchronize_families, name='synchronize-families'),
    
    # ParentProfile URLs
    path('parent-profile/list/', ParentProfileListView.as_view(), name='parent-profile-list'),
    path('parent-profile/create/', ParentProfileCreateView.as_view(), name='parent-profile-create'),
    path('parent-profile/<uuid:pk>/detail/', ParentProfileDetailView.as_view(), name='parent-profile-detail'),
    path('parent-profile/<uuid:pk>/update/', ParentProfileUpdateView.as_view(), name='parent-profile-update'),
    path('parent-account/create/', create_parent_accounts, name='parent-accounts-create'),
    path('parent-credential/export/', export_parent_credentials, name='parent-credentials-export'),
    path('parent-credential/batch/export/', export_parent_credentials_batch, name='parent-credentials-batch-export'),
    
    # ParentAccountCredential URLs
    path('parent-credential/list/', ParentAccountCredentialListView.as_view(), name='parent-account-credential-list'),
    path('parent-credential/create/', ParentAccountCredentialCreateView.as_view(), name='parent-account-credential-create'),
    path('parent-credential/<str:pk>/detail/', ParentAccountCredentialDetailView.as_view(), name='parent-account-credential-detail'),
    path('parent-credential/<str:pk>/update/', ParentAccountCredentialUpdateView.as_view(), name='parent-account-credential-update'),
    
    
    # StudentProfile URLs
    path('student-profile/list/', StudentProfileListView.as_view(), name='student-profile-list'),
    path('student-profile/create/', StudentProfileCreateView.as_view(), name='student-profile-create'),
    path('student-profile/<uuid:pk>/detail/', StudentProfileDetailView.as_view(), name='student-profile-detail'),
    path('student-profile/<uuid:pk>/update/', StudentProfileUpdateView.as_view(), name='student-profile-update'),
    
    # Classroom URLs
    path('classroom/list/', ClassroomListView.as_view(), name='classroom-list'),
    path('classroom/create/', ClassroomCreateView.as_view(), name='classroom-create'),
    path('classroom/<uuid:pk>/detail/', ClassroomDetailView.as_view(), name='classroom-detail'),
    path('classroom/<uuid:pk>/update/', ClassroomUpdateView.as_view(), name='classroom-update'),
    
    # EmployeeProfile URLs
    path('employee-profile/list/', EmployeeProfileListView.as_view(), name='employee-profile-list'),
    path('employee-profile/create/', EmployeeProfileCreateView.as_view(), name='employee-profile-create'),
    path('employee-profile/<uuid:pk>/detail/', EmployeeProfileDetailView.as_view(), name='employee-profile-detail'),
    path('employee-profile/<uuid:pk>/update/', EmployeeProfileUpdateView.as_view(), name='employee-profile-update'),

    # EmployeeAccountCredential URLs
    path('employee-credential/list/', EmployeeAccountCredentialListView.as_view(), name='employee-account-credential-list'),
    path('employee-credential/create/', EmployeeAccountCredentialCreateView.as_view(), name='employee-account-credential-create'),
    path('employee-credential/<str:pk>/detail/', EmployeeAccountCredentialDetailView.as_view(), name='employee-account-credential-detail'),
    path('employee-credential/<str:pk>/update/', EmployeeAccountCredentialUpdateView.as_view(), name='employee-account-credential-update'),
    
    path("export/", export_finances, name="export-finances"),
]
