# accounts/middleware.py
from django.urls import reverse
from django.shortcuts import redirect
from cafette.context import (
    set_current_user,
    set_current_organization,
    set_current_request,
    set_current_profile,
)

EXEMPT_PATHS = (
    "/login/",
    "/logout/",
    "/signup/",   # add signup as exempt
    "/admin/",
    "/static/",
    "/media/",
)

MOBILE_REDIRECT_URL = "/mobile-redirect/"  # your mobile page URL


# --------------------------
# Enforce login + mobile redirect for non-staff
# --------------------------
class LoginRequiredMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        # Skip exempt paths
        if any(request.path_info.startswith(path) for path in EXEMPT_PATHS):
            return self.get_response(request)

        # Redirect anonymous users to login
        if not request.user.is_authenticated:
            return redirect(f"/login/?next={request.path}")

        # Redirect non-staff users to mobile download
        if not request.user.is_staff:
            return redirect(MOBILE_REDIRECT_URL)

        # Staff users continue
        return self.get_response(request)


# --------------------------
# Set current user & organization
# --------------------------
class CurrentUserMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        user = request.user if request.user.is_authenticated else None

        # Set current request & user
        set_current_request(request)
        set_current_user(user)

        if user:
            profile = getattr(user, "profile", None)
            organization = getattr(profile, "current_organization", None)

            set_current_profile(profile)
            set_current_organization(organization)

        return self.get_response(request)


from django.shortcuts import redirect
from django.urls import reverse
# --------------------------
# Force password change for non staff users
# --------------------------
class ForcePasswordChangeMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        user = request.user

        # Paths that should be excluded from redirect loop
        exempt_urls = [
            reverse('accounts:change-password'),  # your password change URL name
            reverse('accounts:logout'),
        ]

        if request.path not in exempt_urls:
            if user.is_authenticated:
                if not user.is_staff and not user.has_changed_password:
                    return redirect('accounts:change-password')

        response = self.get_response(request)
        return response