from django.core.management.base import BaseCommand
from django.db.models import Sum
from decimal import Decimal

from cards.models import CardAccount, CardTransaction


class Command(BaseCommand):
    help = "Reconcile card balances against card transactions"

    def handle(self, *args, **kwargs):

        self.stdout.write("\nCARD BALANCE RECONCILIATION\n")
        self.stdout.write("-" * 60)

        mismatches = 0

        for card in CardAccount.objects.all():

            credits = CardTransaction.objects.filter(
                card_account=card,
                transaction_type="credit"
            ).aggregate(total=Sum("amount"))["total"] or Decimal("0")

            debits = CardTransaction.objects.filter(
                card_account=card,
                transaction_type="debit"
            ).aggregate(total=Sum("amount"))["total"] or Decimal("0")

            computed_balance = credits - debits
            stored_balance = card.balance

            if computed_balance != stored_balance:
                mismatches += 1

                self.stdout.write(
                    f"❌ Card {card.card_number}"
                )

                self.stdout.write(
                    f"   Stored balance : {stored_balance}"
                )

                self.stdout.write(
                    f"   Computed       : {computed_balance}"
                )

                self.stdout.write(
                    f"   Difference     : {computed_balance - stored_balance}"
                )

                self.stdout.write("")

        if mismatches == 0:
            self.stdout.write(self.style.SUCCESS("✅ All cards are consistent"))
        else:
            self.stdout.write(
                self.style.WARNING(
                    f"\n⚠ {mismatches} cards have inconsistent balances"
                )
            )