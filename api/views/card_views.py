import io
import logging
import zipfile
from datetime import datetime, timedelta

from decimal import Decimal, InvalidOperation

from django.db.models import Count, Q, Sum
from django.http import FileResponse, HttpResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.utils.timezone import make_aware, localtime, now
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework import status

from api.permissions import (
    _get_current_organization,
    _get_current_role,
    IsAdminOrSupervisorOfOrganization,
)
from cafette.context import set_current_organization
from cards.models import CardAccount, CardTransaction
from cards.services.card_file_exporter import export_cards_as_zip
from cards.utils import rotate_qr_and_regenerate_file_for_reprintable_cards
from organizations.models import ParentProfile

logger = logging.getLogger(__name__)


def _get_card_daily_purchase_total(card_account: CardAccount) -> Decimal:
    today = timezone.localdate()
    total = (
        CardTransaction.objects.filter(
            card_account=card_account,
            transaction_type=CardTransaction.TransactionType.DEBIT,
            reference__startswith="Sale #",
            created_at__date=today,
        )
        .aggregate(total=Sum("amount"))
        .get("total")
    )
    if total is None:
        return Decimal("0")
    return Decimal(str(total))


def _serialize_daily_limit_payload(card_account: CardAccount) -> dict:
    spent_today = _get_card_daily_purchase_total(card_account)
    daily_limit = card_account.daily_limit
    if daily_limit is None:
        return {
            "card_id": str(card_account.id),
            "spent_today": float(spent_today),
            "daily_limit": None,
            "remaining_limit": None,
        }
    remaining_limit = daily_limit - spent_today
    if remaining_limit < 0:
        remaining_limit = Decimal("0")
    return {
        "card_id": str(card_account.id),
        "spent_today": float(spent_today),
        "daily_limit": float(daily_limit),
        "remaining_limit": float(remaining_limit),
    }


def _get_accessible_card_account(request, card_id: str) -> CardAccount:
    org = _get_current_organization(request)
    if not org:
        raise PermissionError("Aucune organisation assignée.")
    role = _get_current_role(request)
    if role in ("vendor", "cashier", "supervisor", "admin", "super_admin"):
        return get_object_or_404(CardAccount, pk=card_id, organization=org)
    if role == "parent":
        parent_profile = ParentProfile.objects.filter(
            organization=org,
            user=request.user,
        ).prefetch_related("card_accounts").first()
        if not parent_profile:
            raise PermissionError("Accès parent requis.")
        card = parent_profile.card_accounts.filter(
            pk=card_id,
            organization=org,
        ).first()
        if not card:
            raise PermissionError("Accès refusé à cette carte.")
        return card
    raise PermissionError("Accès refusé.")


class CardDailyLimitView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, card_id: str):
        org = _get_current_organization(request)
        if org:
            set_current_organization(org)
        try:
            card_account = _get_accessible_card_account(request, card_id)
        except PermissionError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_403_FORBIDDEN)
        return Response(_serialize_daily_limit_payload(card_account))

    def patch(self, request, card_id: str):
        org = _get_current_organization(request)
        if org:
            set_current_organization(org)
        try:
            card_account = _get_accessible_card_account(request, card_id)
        except PermissionError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_403_FORBIDDEN)
        raw_daily_limit = request.data.get("daily_limit")
        if raw_daily_limit in (None, ""):
            card_account.daily_limit = None
            card_account.save(update_fields=["daily_limit"])
            return Response(_serialize_daily_limit_payload(card_account))
        try:
            daily_limit = Decimal(str(raw_daily_limit))
        except (InvalidOperation, TypeError):
            return Response(
                {"detail": "daily_limit doit être un nombre ou null."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if daily_limit < 0:
            return Response(
                {"detail": "daily_limit doit être supérieur ou égal à 0."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        card_account.daily_limit = daily_limit
        card_account.save(update_fields=["daily_limit"])
        return Response(_serialize_daily_limit_payload(card_account))


class CardStatsView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        org = _get_current_organization(request)
        if org:
            set_current_organization(org)
        if not org:
            return Response({"detail": "Aucune organisation assignée."},
                            status=status.HTTP_403_FORBIDDEN)

        qs = CardAccount.objects.filter(organization=org)

        agg = qs.aggregate(
            total=Count("id"),
            active=Count("id", filter=Q(status=CardAccount.Status.ACTIVE)),
            reprintable=Count("id", filter=Q(status=CardAccount.Status.REPRINT)),
            deactivated=Count("id", filter=Q(status=CardAccount.Status.DEACTIVATED)),
        )

        overdrawn = qs.filter(balance__lt=0).count()

        return Response({
            "total_cards": agg["total"] or 0,
            "active_cards": agg["active"] or 0,
            "reprintable_cards": agg["reprintable"] or 0,
            "deactivated_cards": agg["deactivated"] or 0,
            "overdrawn_cards": overdrawn,
        })


class CardBatchExportView(APIView):
    """Export ZIP de toutes les cartes actives/non assignées (GET)."""
    permission_classes = [IsAdminOrSupervisorOfOrganization]

    def get(self, request):
        try:
            org = _get_current_organization(request)
            if org:
                set_current_organization(org)
            if not org:
                return Response(
                    {"detail": "Aucune organisation assignée."},
                    status=status.HTTP_403_FORBIDDEN,
                )

            cards = CardAccount.objects.filter(
                organization=org,
                status__in=[CardAccount.Status.ACTIVE, CardAccount.Status.UNASSIGNED],
            )
            if not cards.exists():
                return Response(
                    {"detail": "Aucune carte à exporter."},
                    status=status.HTTP_404_NOT_FOUND,
                )

            zip_content = export_cards_as_zip(
                cards, zip_name=f"organization_{org.id}_cards.zip"
            )
            response = HttpResponse(
                zip_content.read(), content_type="application/zip"
            )
            response["Content-Disposition"] = (
                f'attachment; filename="{zip_content.name}"'
            )
            return response
        except Exception as exc:
            logger.exception("CardBatchExportView failed")
            return Response(
                {"detail": f"Erreur lors de l'export : {str(exc)}"},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )


class CardRotateAndExportView(APIView):
    """Rotation QR + régénération PDF + export ZIP des cartes reprintable (POST)."""
    permission_classes = [IsAdminOrSupervisorOfOrganization]

    def post(self, request):
        try:
            org = _get_current_organization(request)
            if org:
                set_current_organization(org)
            if not org:
                return Response(
                    {"detail": "Aucune organisation assignée."},
                    status=status.HTTP_403_FORBIDDEN,
                )

            cards = rotate_qr_and_regenerate_file_for_reprintable_cards()
            org_cards = [c for c in cards if c.organization_id == org.id]

            if not org_cards:
                return Response(
                    {"detail": "Aucune carte à réimprimer dans cette organisation."},
                    status=status.HTTP_404_NOT_FOUND,
                )

            zip_buffer = io.BytesIO()
            with zipfile.ZipFile(zip_buffer, "w", zipfile.ZIP_DEFLATED) as zip_file:
                for card in org_cards:
                    if not card.card_file:
                        continue
                    try:
                        card.card_file.open("rb")
                        zip_file.writestr(
                            f"card_{card.card_number}_v{card.qr_version}.pdf",
                            card.card_file.read(),
                        )
                        card.card_file.close()
                    except Exception:
                        pass

            zip_buffer.seek(0)
            return FileResponse(
                zip_buffer,
                as_attachment=True,
                filename="reprintable_cards.zip",
                content_type="application/zip",
            )
        except Exception as exc:
            logger.exception("CardRotateAndExportView failed")
            return Response(
                {"detail": f"Erreur lors de la rotation/export : {str(exc)}"},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )


class CardExportRotatedView(APIView):
    """Export ZIP des PDFs des cartes rotated dans une plage de dates (GET).

    Query params : ?start_date=YYYY-MM-DD&end_date=YYYY-MM-DD
    """
    permission_classes = [IsAdminOrSupervisorOfOrganization]

    def get(self, request):
        try:
            org = _get_current_organization(request)
            if org:
                set_current_organization(org)
            if not org:
                return Response(
                    {"detail": "Aucune organisation assignée."},
                    status=status.HTTP_403_FORBIDDEN,
                )

            start_date = request.query_params.get("start_date")
            end_date = request.query_params.get("end_date")

            try:
                if not start_date and not end_date:
                    today = localtime(now()).date()
                    start = make_aware(datetime.combine(today, datetime.min.time()))
                    end = start + timedelta(days=1)
                    start_label = end_label = today.strftime("%Y-%m-%d")
                elif not start_date or not end_date:
                    return Response(
                        {"detail": "Les paramètres start_date et end_date sont requis ensemble."},
                        status=status.HTTP_400_BAD_REQUEST,
                    )
                else:
                    start = make_aware(datetime.strptime(start_date, "%Y-%m-%d"))
                    end = make_aware(datetime.strptime(end_date, "%Y-%m-%d")) + timedelta(days=1)
                    start_label = start_date
                    end_label = end_date
            except ValueError:
                return Response(
                    {"detail": "Format de date invalide. Utilisez YYYY-MM-DD."},
                    status=status.HTTP_400_BAD_REQUEST,
                )

            cards = CardAccount.objects.filter(
                organization=org,
                qr_rotated_at__gte=start,
                qr_rotated_at__lt=end,
            ).exclude(card_file="")

            if not cards.exists():
                return Response(
                    {"detail": f"Aucune carte rotated trouvée entre {start_label} et {end_label}."},
                    status=status.HTTP_404_NOT_FOUND,
                )

            zip_buffer = io.BytesIO()
            exported = 0
            with zipfile.ZipFile(zip_buffer, "w", zipfile.ZIP_DEFLATED) as zip_file:
                for card in cards:
                    if not card.card_file:
                        continue
                    try:
                        card.card_file.open("rb")
                        zip_file.writestr(
                            f"card_{card.card_number}_v{card.qr_version}.pdf",
                            card.card_file.read(),
                        )
                        card.card_file.close()
                        exported += 1
                    except Exception:
                        pass

            if exported == 0:
                return Response(
                    {"detail": "Aucun PDF valide trouvé pour l'export."},
                    status=status.HTTP_404_NOT_FOUND,
                )

            zip_buffer.seek(0)
            return FileResponse(
                zip_buffer,
                as_attachment=True,
                filename=f"rotated_cards_{start_label}_to_{end_label}.zip",
                content_type="application/zip",
            )
        except Exception as exc:
            logger.exception("CardExportRotatedView failed")
            return Response(
                {"detail": f"Erreur lors de l'export des rotated : {str(exc)}"},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )
