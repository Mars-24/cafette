from rest_framework.permissions import BasePermission


def _is_user_auto_admin(user):
    """Détermine si l'utilisateur doit être traité comme administrateur."""
    if not user:
        return False
    if getattr(user, "is_superuser", False) or getattr(user, "is_staff", False):
        return True
    return bool(getattr(user, "is_platform_admin", False))


def _get_current_organization(request):
    """Return the user's current organization (from profile or first role).
    Auto-persists when found via role so subsequent requests are faster."""
    cached = getattr(request, "_current_organization", None)
    if cached is not None:
        return cached
    if not request.user.is_authenticated:
        return None
    profile = getattr(request.user, 'profile', None)
    if profile and profile.current_organization_id:
        request._current_organization = profile.current_organization
        return request._current_organization
    from accounts.models import UserOrganizationRole
    role_obj = UserOrganizationRole.objects.filter(
        user=request.user
    ).select_related('organization').first()
    if role_obj:
        if profile:
            profile.current_organization = role_obj.organization
            profile.save(update_fields=["current_organization"])
        request._current_organization = role_obj.organization
        return request._current_organization
    request._current_organization = None
    return None


def _get_current_role(request):
    """Return the user's role in current organization, or None."""
    cached = getattr(request, "_current_role", None)
    if cached is not None:
        return cached
    if not request.user.is_authenticated:
        return None
    org = _get_current_organization(request)
    if not org:
        request._current_role = None
        return request._current_role
    role = request.user.get_role(org)
    if _is_user_auto_admin(request.user):
        request._current_role = role or 'admin'
        return request._current_role
    request._current_role = role
    return request._current_role


class IsCardholder(BasePermission):
    """Allow access for users with cardholder or parent role (or who have a linked CardAccount)."""
    message = "Cardholder or parent access required."

    def has_permission(self, request, view):
        if not request.user.is_authenticated:
            return False
        role = _get_current_role(request)
        if role == 'cardholder':
            return True
        if role == 'parent':
            return True
        # Also allow if user has a card account (e.g. student/employee profile)
        return hasattr(request.user, 'card_account') and request.user.card_account is not None


class IsVendorOrCashierOrSupervisor(BasePermission):
    """Allow access for vendor, cashier, supervisor, or admin roles."""
    message = "Vendor, cashier, supervisor or admin access required."

    def has_permission(self, request, view):
        if not request.user.is_authenticated:
            return False
        role = _get_current_role(request)
        if _is_user_auto_admin(request.user):
            return True
        return role in ('vendor', 'cashier', 'supervisor', 'admin', 'super_admin')


class IsAdminOfOrganization(BasePermission):
    """Allow access only for admin role in the current organization."""
    message = "Admin access required for this organization."

    def has_permission(self, request, view):
        if not request.user.is_authenticated:
            return False
        role = _get_current_role(request)
        if _is_user_auto_admin(request.user):
            return True
        return role in ('admin', 'super_admin')


class IsAdminOrSupervisorOfOrganization(BasePermission):
    """Allow access for admin/super_admin or supervisor role in the current organization."""
    message = "Admin or supervisor access required for this organization."

    def has_permission(self, request, view):
        if not request.user.is_authenticated:
            return False
        role = _get_current_role(request)
        if _is_user_auto_admin(request.user):
            return True
        return role in ('admin', 'super_admin', 'supervisor')
