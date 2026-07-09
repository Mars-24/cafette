from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework import status
from rest_framework.views import APIView

from cards.models import CardAccount

from api.services.consultation_token import parse_consultation_token


class PublicCardConsultationView(APIView):
    permission_classes = [AllowAny]

    def get(self, request):
        token = (request.query_params.get("token") or "").strip()
        qr_hash = (request.query_params.get("qr_hash") or "").strip()
        payload = parse_consultation_token(token) if token else None
        if payload is None and not qr_hash:
            return Response(
                {"detail": "Paramètre token ou qr_hash requis."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        lookup = CardAccount._base_manager.filter(
            status=CardAccount.Status.ACTIVE,
            is_active=True,
        )
        if payload is not None:
            lookup = lookup.filter(id=payload.card_id)
        else:
            lookup = lookup.filter(qr_hash=qr_hash)
        card = lookup.first()
        if card is None:
            return Response(
                {"detail": "Carte introuvable ou inactive."},
                status=status.HTTP_404_NOT_FOUND,
            )
        return Response(
            {
                "id": str(card.id),
                "balance": card.balance,
                "holder_first_name": card.holder_first_name or "",
                "holder_last_name": card.holder_last_name or "",
            },
            status=status.HTTP_200_OK,
        )
