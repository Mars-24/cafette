#!/bin/bash
echo "================================================================="
echo "  Vérification et correction - FedaPay"
echo "================================================================="
echo ""
source venv/bin/activate
python manage.py shell << 'EOF'
from cards.models import CardRecharge, CardTransaction, CardAccount
from django.utils import timezone

print("=" * 70)
print(" Vérification des recharges")
print("=" * 70)
print()

recharges = CardRecharge.objects.all().order_by('-created_at')[:5]
if recharges.exists():
    print(f"Total recharges: {CardRecharge.objects.count()}")
    print()
    for r in recharges:
        print(f"Recharge: {r.reference}")
        print(f"  Status: {r.status}")
        print(f"  Montant: {r.amount} FCFA")
        print(f"  Carte: {r.card_account.card_number}")
        print(f"  Solde carte: {r.card_account.balance} FCFA")
        
        tx = CardTransaction.objects.filter(reference=r.reference).first()
        if tx:
            print(f"  ✓ Transaction existe")
        else:
            print(f"  ✗ Pas de transaction")
            if r.status == 'completed':
                print(f"  → Création transaction manuelle...")
                tx = CardTransaction.objects.create(
                    reference=r.reference,
                    card_account=r.card_account,
                    amount=r.amount,
                    transaction_type=CardTransaction.TransactionType.CREDIT,
                )
                r.card_account.balance += r.amount
                r.card_account.save(update_fields=['balance'])
                print(f"  ✓ Compte crédité! Nouveau solde: {r.card_account.balance} FCFA")
        print()
else:
    print("❌ Aucune recharge trouvée!")
    print()
    print("Le paiement FedaPay fonctionne mais la transaction")
    print("n'est pas créée dans la base de données.")
    print()
    print("Vérifiez les logs du serveur pour:")
    print("  [DEBUG] Sending FedaPay transaction request")
    print("  [--- FEDAPAY CALLBACK RECEIVED ---]")

print()
EOF
