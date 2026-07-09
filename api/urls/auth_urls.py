from django.urls import path
from rest_framework_simplejwt.views import TokenObtainPairView, TokenRefreshView
from api.serializers.auth_ import CustomTokenObtainPairSerializer
from api.views.auth_views import MeView


class CustomTokenObtainPairView(TokenObtainPairView):
    """Custom login view that accepts email, phone, or unique_identifier"""
    serializer_class = CustomTokenObtainPairSerializer


urlpatterns = [
    path('login/', CustomTokenObtainPairView.as_view(), name='token_obtain_pair'),
    path('refresh/', TokenRefreshView.as_view(), name='token_refresh'),
    path('me/', MeView.as_view(), name='me'),
]
