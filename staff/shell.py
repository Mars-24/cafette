from accounts.models import CustomUser

from .models import StaffProfile


def sync_staff_profile(user):
    """
    Create or update StaffProfile ONLY for staff users.
    """
    if not user or not user.is_staff:
        StaffProfile.objects.filter(user=user).delete()
        return None

    # Optional safety: skip if no email
    if not user.email:
        return None

    profile, created = StaffProfile.objects.get_or_create(
        user=user,
        defaults={
            "email": user.email,
            "first_name": user.first_name,
            "last_name": user.last_name,
        },
    )

    updated = False

    if profile.email != user.email:
        profile.email = user.email
        updated = True

    if profile.first_name != user.first_name:
        profile.first_name = user.first_name
        updated = True

    if profile.last_name != user.last_name:
        profile.last_name = user.last_name
        updated = True

    if updated:
        profile.save()

    # ✅ Handle organization properly
    if hasattr(user, "profile") and user.profile:
        org = user.profile.current_organization

        if org:
            profile.organizations.set([org])  # convert to list
        else:
            profile.organizations.clear()

    return profile


def sync_all_staff_profiles():
    """
    Sync StaffProfile for all users with is_staff=True
    """
    count = 0

    for user in CustomUser.objects.filter(is_staff=True).iterator():
        sync_staff_profile(user)
        count += 1

    return count