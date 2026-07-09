from django.contrib.auth.backends import BaseBackend
from django.contrib.auth import get_user_model
from django.db.models import Q

User = get_user_model()

class EmailPhoneBackend(BaseBackend):
    def authenticate(self, request, email_or_phone_number=None, password=None, **kwargs):
        if not email_or_phone_number or not password:
            return None

        try:
            user = User.objects.get(
                Q(email=email_or_phone_number) |
                Q(phone_number=email_or_phone_number) |
                Q(unique_identifier=email_or_phone_number)
            )
        except User.DoesNotExist:
            return None

        if user.check_password(password):
            return user
        return None

    def get_user(self, user_id):
        try:
            return User.objects.get(pk=user_id)
        except User.DoesNotExist:
            return None