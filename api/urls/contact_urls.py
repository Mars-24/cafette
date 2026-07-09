"""
URLs pour l'API de contact
"""
from django.urls import path
from api.views import contact_views

urlpatterns = [
    path('send/', contact_views.send_contact_email, name='contact-send'),
]
