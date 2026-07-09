"""Helpers pour le statut d'annulation des ventes (Sale)."""

from typing import Optional

from django.db.models import Q

# Statuts considérés comme annulés (aligné CardRecharge).
SALE_CANCELED_STATUSES = ('cancelled', 'canceled')


def sale_status_is_canceled(status: Optional[str]) -> bool:
    if not status:
        return False
    return status.strip().lower() in SALE_CANCELED_STATUSES


def sale_notes_indicate_canceled(notes: Optional[str]) -> bool:
    """Rétrocompatibilité : ventes annulées avant migration status."""
    if not notes:
        return False
    upper = notes.upper()
    return 'ANNULE' in upper or 'ANNUL' in upper


def active_sales_q() -> Q:
    """QuerySet filter : ventes non annulées (pour agrégats SQL)."""
    return (
        ~Q(status__in=SALE_CANCELED_STATUSES)
        & ~Q(notes__icontains='ANNUL')
    )
