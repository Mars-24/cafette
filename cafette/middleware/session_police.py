from django.conf import settings
from django.shortcuts import redirect
from django.urls import reverse
from urllib.parse import urlencode


class RequireSessionKeyMiddleware:
    """
    If user is authenticated but required session key is missing,
    redirect them to a safe page (or login) exactly once.

    Also prevents redirect loops by exempting login/logout/admin/static paths.
    """

    REQUIRED_SESSION_KEY = "current_organization_id"  # change to yours

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        path = request.path

        # Exempt paths (VERY IMPORTANT to avoid loops)
        exempt_prefixes = [
            settings.LOGIN_URL,            # e.g. "/accounts/login/"
            reverse("logout") if self._has_url("logout") else "/logout/",
            "/admin/",
            "/static/",
            "/media/",
        ]

        if any(path.startswith(p) for p in exempt_prefixes if p):
            return self.get_response(request)

        # If not authenticated, let LoginRequiredMixin handle it
        if not request.user.is_authenticated:
            return self.get_response(request)

        # If authenticated but required session key missing -> redirect once
        if not request.session.get(self.REQUIRED_SESSION_KEY):
            login_url = settings.LOGIN_URL

            # redirect to login with next, but only if we're not already there
            query = urlencode({"next": request.get_full_path()})
            return redirect(f"{login_url}?{query}")

        return self.get_response(request)

    def _has_url(self, name):
        try:
            reverse(name)
            return True
        except Exception:
            return False
