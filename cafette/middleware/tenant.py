from django.core.exceptions import PermissionDenied
from organizations.models import Organization
from cafette.context import (
    set_current_request,
    set_current_user,
    set_current_organization,
)


def _safe_get_session_org_id(request):
    try:
        return request.session.get("active_org_id")
    except Exception:
        return None


class TenantContextMiddleware:
    """
    Resolves and sets:
    - current request
    - current user
    - active organization context

    Rules:

    - Platform admins / superusers:
        Can switch freely via session["active_org_id"]

    - Regular users:
        Can only switch between organizations
        where they have a UserOrganizationRole
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):

        set_current_request(request)

        user = getattr(request, "user", None)
        set_current_user(user)

        org = None

        if user and user.is_authenticated:

            profile = getattr(user, "profile", None)
            session_org_id = _safe_get_session_org_id(request)

            # -------------------------------------------------
            # 1️⃣ Platform Admin / Superuser
            # -------------------------------------------------
            if user.is_superuser or user.is_platform_admin:

                if session_org_id:
                    org = Organization.objects.filter(id=session_org_id).first()

                if not org and profile:
                    org = profile.current_organization

            # -------------------------------------------------
            # 2️⃣ Regular Users (role-based)
            # -------------------------------------------------
            else:

                # Fetch allowed organizations via roles
                allowed_orgs = Organization.objects.filter(
                    user_roles__user=user
                ).distinct()

                if session_org_id:
                    candidate = allowed_orgs.filter(id=session_org_id).first()

                    if not candidate:
                        raise PermissionDenied(
                            "You do not have access to this organization."
                        )

                    org = candidate
                else:
                    org = profile.current_organization if profile else None

                # Fallback: first allowed org
                if not org:
                    org = allowed_orgs.first()

            # Persist org in profile if changed
            if profile and org and profile.current_organization_id != org.id:
                profile.current_organization = org
                profile.save(update_fields=["current_organization"])

        set_current_organization(org)

        return self.get_response(request)
