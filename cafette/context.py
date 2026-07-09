import threading

_thread_locals = threading.local()

# -------------------------------------------------
# Current request
# -------------------------------------------------
def set_current_request(request):
    _thread_locals.request = request

def get_current_request():
    return getattr(_thread_locals, "request", None)


# -------------------------------------------------
# Current user
# -------------------------------------------------
def set_current_user(user):
    _thread_locals.user = user

def get_current_user():
    return getattr(_thread_locals, "user", None)


# -------------------------------------------------
# Current organization (IMPORTANT)
# -------------------------------------------------
def set_current_organization(organization):
    """
    Store the current organization (establishment) for the request.
    """
    _thread_locals.organization = organization

def get_current_organization():
    """
    Retrieve the current organization (or None).
    """
    return getattr(_thread_locals, "organization", None)


# -------------------------------------------------
# Optional: profile
# -------------------------------------------------
def set_current_profile(profile):
    _thread_locals.profile = profile

def get_current_profile():
    return getattr(_thread_locals, "profile", None)


# -------------------------------------------------
# Admin request detection
# -------------------------------------------------
def is_admin_request():
    request = get_current_request()
    user = get_current_user()

    if not request or not hasattr(request, "path"):
        return False

    return request.path.startswith("/admin/") and getattr(user, "is_staff", False)


def is_privileged_user(user):
    if not user:
        return False
    return bool(getattr(user, "is_staff", False) or getattr(user, "is_superuser", False))

