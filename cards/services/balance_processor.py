from django.db import models, transaction
from cards.models import CardDebit, CardRecharge, CardTransaction


def process_recharge(recharge: CardRecharge):
    """
    Idempotent: safe to call multiple times.
    """
    should_have_tx = (
        recharge.payment_method == "cash" or
        (recharge.payment_method == "mobile" and recharge.status == "completed")
    )

    if not should_have_tx:
        return

    txn, created = CardTransaction._base_manager.get_or_create(
        reference=str(recharge.id),
        transaction_type=CardTransaction.TransactionType.CREDIT,
        defaults={
            "card_account": recharge.card_account,
            "amount": recharge.amount,
            "description": f"Recharge {recharge.id}",
        },
    )

    if not created:
        updated = False

        if txn.amount != recharge.amount:
            txn.amount = recharge.amount
            updated = True

        if txn.card_account_id != recharge.card_account_id:
            txn.card_account = recharge.card_account
            updated = True

        if updated:
            txn.save(update_fields=["amount", "card_account"])


def process_debit(debit: CardDebit):

    with transaction.atomic():

        if debit.reference:

            recharge = CardRecharge._base_manager.filter(
                pk=debit.reference
            ).first()

            if recharge:

                if debit.amount > recharge.amount:
                    raise ValueError("Debit exceeds recharge")

                recharge.amount -= debit.amount

                recharge.save(update_fields=["amount"])

        CardTransaction._base_manager.update_or_create(
            reference=str(debit.id),
            transaction_type=CardTransaction.TransactionType.DEBIT,
            defaults={
                "card_account": debit.card_account,
                "amount": debit.amount,
                "description": f"Debit {debit.id}",
            }
        )