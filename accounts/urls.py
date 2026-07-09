from django.urls import path
from .views import *

app_name = 'accounts'

urlpatterns = [
    # Auth and Registration URLs-----------------------------------------------------------
    path('signup/', signupView, name='signup'),
    path('login/', loginView, name='login'),
    path('logout/', logoutUser, name='logout'),
    path('change-password/', change_password, name='change-password'),

    
    # OTP URLs----------------------------------------------------------------------------
    path('otp/verify/', VerifyOtpView.as_view(), name='otp-verify'),
    path('otp/resend/', ResendOtpView.as_view(), name='otp-resend'),

    # User analytics URLs-------------------------------------------------------------------------
    path('user-analytics/', user_analytics, name='user-analytics'),
    # Permission ----------------------------
    path('user-permissions/list/', PermissionListView.as_view(), name='user-permission-list'),
    path('user-permissions/<uuid:pk>/update/', PermissionUpdateView.as_view(), name='user-permission-update'),
    
    # User and Profile URLs-------------------------------------------------------------------------
    path('users/list/', CustomUserListView.as_view(), name='user-list'),
    path('users/create/', CustomUserCreateView.as_view(), name='user-create'),
    path('users/detail/<uuid:pk>/', CustomUserDetailView.as_view(), name='user-detail'),
    path('users/<uuid:pk>/update/', CustomUserUpdateView.as_view(), name='user-update'),
    path('users/<uuid:pk>/preview/', user_preview, name='user-preview'),
    path('users/profiles/<uuid:pk>/update/', ProfileUpdateView.as_view(), name='user-profile-update'),
    path("account/archive/", ArchiveAccountView.as_view(), name="archive-account"),
    
    # User invitations URLs --------------------------------------------------------------
    path('users/user-invitations/list/', UserInvitationListView.as_view(), name='user-invitation-list'),
    path('users/user-invitations/create/', UserInvitationCreateView.as_view(), name='user-invitation-create'),
    path('users/user-invitations/export/', export_invitations_view, name='export-invitations'),

]
