#!/usr/bin/env python3
"""Test pour voir si FedaPay retourne des instructions USSD"""
import requests
import json
import os

FEDAPAY_API_KEY = "sk_live_EHFYZY2nCIyH3p-O-4zC2inh"
FEDAPAY_API_URL = "https://api.fedapay.com/v1"

headers = {
    "Authorization": f"Bearer {FEDAPAY_API_KEY}",
    "Content-Type": "application/json",
    "Accept": "application/json",
}

# Test avec include_payment_instructions
payload = {
    "description": "Test USSD instructions",
    "amount": 500,
    "currency": {"iso": "XOF"},
    "mode": "mtn",
    "include_payment_instructions": True,  # Essayer ce paramètre
    "customer": {
        "firstname": "Test",
        "lastname": "User",
        "email": "test@example.com",
        "phone_number": {
            "number": "+22997000000",
            "country": "bj"
        }
    }
}

print("=" * 70)
print("Test 1: Avec include_payment_instructions=True")
print("=" * 70)

try:
    response = requests.post(
        f"{FEDAPAY_API_URL}/transactions",
        headers=headers,
        json=payload,
        timeout=30,
    )
    
    data = response.json()
    transaction = data.get("v1/transaction", {})
    
    print(f"Status: {response.status_code}")
    print("\nChamps disponibles:")
    for key in sorted(transaction.keys()):
        value = transaction[key]
        if isinstance(value, (str, int, bool, type(None))):
            print(f"  {key}: {value}")
    
    # Chercher des instructions de paiement
    print("\n" + "=" * 70)
    print("Recherche d'instructions USSD ou code:")
    print("=" * 70)
    
    ussd_fields = [k for k in transaction.keys() if 'ussd' in k.lower() or 'code' in k.lower() or 'instruction' in k.lower()]
    if ussd_fields:
        print(f"✓ Champs trouvés: {ussd_fields}")
        for field in ussd_fields:
            print(f"  {field}: {transaction[field]}")
    else:
        print("✗ Aucun champ USSD trouvé")
        
except Exception as e:
    print(f"Erreur: {e}")

print("\n" + "=" * 70)
print("Conclusion:")
print("=" * 70)
print("""
FedaPay utilise principalement un modèle de redirection web.
Pour un paiement USSD direct, vous avez deux options:

1. Utiliser l'API FedaPay telle quelle (redirection web)
   → L'utilisateur est redirigé vers une page FedaPay
   → Sur cette page, il peut choisir son opérateur
   → Il reçoit alors le code USSD à composer

2. Utiliser une API mobile money directe (Semoa/CashPay)
   → Vous envoyez une requête de paiement directement
   → L'utilisateur reçoit une notification USSD sur son téléphone
   → Il compose le code pour confirmer

Vous avez déjà Semoa configuré dans votre .env!
""")
