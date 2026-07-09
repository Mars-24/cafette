from rest_framework import serializers
from accounts.models import Profile


class UserMeSerializer(serializers.Serializer):
    """Light user + profile for /auth/me/."""
    id = serializers.UUIDField(read_only=True)
    username = serializers.CharField(read_only=True)
    first_name = serializers.CharField(read_only=True)
    last_name = serializers.CharField(read_only=True)
    email = serializers.EmailField(read_only=True, allow_blank=True)
    phone_number = serializers.SerializerMethodField()
    current_organization_id = serializers.SerializerMethodField()
    current_organization_name = serializers.SerializerMethodField()
    current_role = serializers.SerializerMethodField()
    is_platform_admin = serializers.SerializerMethodField()
    is_superuser = serializers.SerializerMethodField()
    is_super_admin = serializers.SerializerMethodField()

    def get_phone_number(self, user):
        p = getattr(user, 'phone_number', None)
        return str(p) if p else ''

    def get_current_organization_id(self, user):
        profile = getattr(user, 'profile', None)
        if profile and profile.current_organization_id:
            return str(profile.current_organization_id)
        return None

    def get_current_organization_name(self, user):
        profile = getattr(user, 'profile', None)
        if profile and profile.current_organization:
            return profile.current_organization.name
        return None

    def get_current_role(self, user):
        profile = getattr(user, 'profile', None)
        if not profile:
            return None
        if profile.current_organization_role:
            return profile.current_organization_role.role
        if profile.current_organization:
            return user.get_role(profile.current_organization)
        return None

    def get_is_platform_admin(self, user):
        profile = getattr(user, 'profile', None)
        if profile and hasattr(profile, 'is_platform_admin'):
            return bool(profile.is_platform_admin)
        return bool(getattr(user, 'is_platform_admin', False))

    def get_is_superuser(self, user):
        return bool(getattr(user, 'is_superuser', False))

    def get_is_super_admin(self, user):
        return self.get_is_superuser(user) or self.get_is_platform_admin(user)
