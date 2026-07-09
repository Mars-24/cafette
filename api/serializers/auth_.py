from rest_framework_simplejwt.serializers import TokenObtainPairSerializer
from django.contrib.auth import authenticate
from rest_framework import exceptions, serializers
from django.utils.translation import gettext_lazy as _
from rest_framework_simplejwt.settings import api_settings


class CustomTokenObtainPairSerializer(TokenObtainPairSerializer):
    """
    Custom JWT serializer that accepts email, phone_number, or unique_identifier
    instead of just the default USERNAME_FIELD (email).

    This allows mobile and web clients to send 'email' field containing
    any type of identifier (email, phone, or unique_identifier).
    """

    def __init__(self, *args, **kwargs):
        super(TokenObtainPairSerializer, self).__init__(*args, **kwargs)
        # Override to accept 'email' as a generic identifier field
        self.fields['email'] = serializers.CharField(write_only=True)
        self.fields['password'] = serializers.CharField(
            write_only=True,
            style={'input_type': 'password'}
        )

    def validate(self, attrs):
        # Get the identifier (could be email, phone, or unique_identifier)
        identifier = attrs.get('email', '')
        password = attrs.get('password', '')

        # Use the custom auth backend that supports email/phone/identifier
        authenticate_kwargs = {
            'email_or_phone_number': identifier,
            'password': password,
        }

        try:
            authenticate_kwargs['request'] = self.context['request']
        except KeyError:
            pass

        self.user = authenticate(**authenticate_kwargs)

        if not api_settings.USER_AUTHENTICATION_RULE(self.user):
            raise exceptions.AuthenticationFailed(
                self.error_messages.get('no_active_account',
                    _('No active account found with the given credentials')),
                'no_active_account',
            )

        # Generate tokens
        refresh = self.get_token(self.user)

        data = {
            'refresh': str(refresh),
            'access': str(refresh.access_token),
        }

        if api_settings.UPDATE_LAST_LOGIN:
            from django.contrib.auth.models import update_last_login
            update_last_login(None, self.user)

        return data
