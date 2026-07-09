from django.db import models, transaction as db_transaction
from django.db.models import F
from django.db.models.signals import post_save, post_delete, pre_save
from django.dispatch import receiver
from django.utils import timezone

from cards.services.balance_processor import process_recharge, process_debit
from .models import *


# -------------------------------
# CardRecharge Signals 
# -------------------------------
@receiver(pre_save, sender=CardRecharge)
def cache_old_recharge_status(sender, instance, **kwargs):
    """Cache old status before save for transition detection."""
    if instance.pk:
        try:
            old = sender._base_manager.get(pk=instance.pk)
            instance._old_status = old.status
        except sender.DoesNotExist:
            instance._old_status = None
    else:
        instance._old_status = None


@receiver(post_save, sender=CardRecharge)
def handle_recharge_balance(sender, instance, created, **kwargs):
    """
    Directly affect card balance when a recharge becomes completed.
    
    - Created as completed: credit balance
    - Updated to completed: credit balance
    - Already completed, no change: do nothing
    """
    
    # Only process completed recharges
    if instance.status != "completed":
        return
    
    old_status = getattr(instance, "_old_status", None)
    
    # CREATED with completed status (e.g., cash)
    if created and instance.status == "completed":
        _credit_account(instance)
        return
    
    # UPDATED to completed from non-completed (e.g., mobile webhook)
    if not created and old_status != "completed":
        _credit_account(instance)
        return
    
    # Already completed, no status change — do nothing
    # (idempotency: balance already credited)


@receiver(post_delete, sender=CardRecharge)
def handle_recharge_delete(sender, instance, **kwargs):
    """
    Reverse balance credit when a completed recharge is deleted.
    """
    
    # Only reverse if it was actually completed
    if instance.status != "completed":
        return
    
    _debit_account(instance)


# -------------------------------
# CardDebit Signals 
# -------------------------------
@receiver(post_save, sender=CardDebit)
def handle_debit(sender, instance, **kwargs):
    process_debit(instance)


# -------------------------------
# CardTransaction Signals 
# -------------------------------
@receiver(pre_save, sender=CardTransaction)
def cache_old_transaction(sender, instance, **kwargs):
    if instance.pk:
        try:
            old_instance = sender.objects.get(pk=instance.pk)
            instance._old_amount = old_instance.amount
            instance._old_type = old_instance.transaction_type
        except sender.DoesNotExist:
            instance._old_amount = 0
            instance._old_type = instance.transaction_type
    else:
        instance._old_amount = 0
        instance._old_type = instance.transaction_type


@receiver(post_save, sender=CardTransaction)
def update_balance_on_save(sender, instance, created, **kwargs):
    if created:
        # Apply full amount for new transaction
        if instance.transaction_type == CardTransaction.TransactionType.CREDIT:
            delta = instance.amount
        else:
            delta = -instance.amount
    else:
        # Update: remove old value, then apply new value
        old_delta = (
            instance._old_amount
            if instance._old_type == CardTransaction.TransactionType.CREDIT
            else -instance._old_amount
        )

        new_delta = (
            instance.amount
            if instance.transaction_type == CardTransaction.TransactionType.CREDIT
            else -instance.amount
        )

        delta = new_delta - old_delta

    if delta != 0:
        CardAccount.objects.filter(pk=instance.card_account_id).update(
            balance=F("balance") + delta
        )


@receiver(post_delete, sender=CardTransaction)
def update_balance_on_delete(sender, instance, **kwargs):
    """
    Reverse the effect of the deleted transaction on the card balance.
    """
    if instance.transaction_type == CardTransaction.TransactionType.CREDIT:
        # Deleting a credit → subtract it from balance
        delta = -instance.amount
    else:
        # Deleting a debit → add it back to balance
        delta = instance.amount

    if delta != 0:
        CardAccount.objects.filter(pk=instance.card_account_id).update(
            balance=F("balance") + delta
        )


# -------------------------------
# Helper Functions 
# -------------------------------
def _credit_account(recharge):
    """
    Credit card account balance for a completed recharge.
    Idempotent: safe to call multiple times.
    """
    # Already credited?
    if recharge.balance_credited_at:
        return

    with db_transaction.atomic():
        # Lock account row
        account = CardAccount._base_manager.select_for_update().get(
            pk=recharge.card_account_id
        )
        
        old_balance = account.balance
        account.balance = F("balance") + recharge.amount
        account.save(update_fields=["balance", "updated_at"])
        account.refresh_from_db()
        
        print(
            f"[CREDIT] Card {account.card_number}: "
            f"{old_balance} → {account.balance} FCFA "
            f"(recharge {recharge.reference or recharge.pk})"
        )


def _debit_account(recharge):
    """
    Debit (reverse credit) card account balance when completed recharge is deleted.
    """
    with db_transaction.atomic():
        account = CardAccount._base_manager.select_for_update().get(
            pk=recharge.card_account_id
        )
        
        old_balance = account.balance
        account.balance = F("balance") - recharge.amount
        account.save(update_fields=["balance", "updated_at"])
        account.refresh_from_db()
        
        print(
            f"[DEBIT-REVERSE] Card {account.card_number}: "
            f"{old_balance} → {account.balance} FCFA "
            f"(deleted recharge {recharge.reference or recharge.pk})"
        )