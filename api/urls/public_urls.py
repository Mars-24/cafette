from django.urls import path
from api.views.public_views import PublicCardConsultationView


urlpatterns = [
    path(
        "card-consultation/",
        PublicCardConsultationView.as_view(),
        name="public-card-consultation",
    ),
]
