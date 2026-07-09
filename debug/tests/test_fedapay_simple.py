#!/usr/bin/env python3
"""Script simple pour tester l'API FedaPay"""
import requests
import json
import os

# Configuration depuis .env
FEDAPAY_API_KEY = os.getenv("FEDAPAY_API_KEY", "sk_live_EHFYZY2nCIyH3p-O-4zC2inh")
FEDAPAY_ENVIRONMENT = os.getenv("FEDAPAY_ENVIRONMENT", "live")
FEDAPAY_API_URL = "https://api.fedapay.com/v1" if FEDAPAY_ENVIRONMENT == "live" else "https://sandbox-api.fedapay.com/v1"

print("=" * 70)
print("  Test API FedaPay - Diagnostic")
print("=" * 70)
print(f"Environnement: {FEDAPAY_ENVIRONMENT}")
print(f"API URL: {FEDAPAY_API_URL}")
print(f"API Key: {FEDAPAY_API_KEY[:15]}...")
print("=" * 70)
print()

headers = {
    "Authorization": f"Bearer {FEDAPAY_API_KEY}",
    "Content-Type": "application/json",
    "Accept": "application/json",
}

# Test avec TMoney
payload = {
    "description": "Test recharge carte TMoney",
    "amount": 500,
    "currency": {
        "iso": "XOF"
    },
    "mode": "mtn",  # TMoney
    "callback_url": "https://example.com/callback",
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

print("Payload:")
print(json.dumps(payload, indent=2))
print("\n" + "=" * 70)
print("Envoi de la requête...")
print("=" * 70 + "\n")

try:
    response = requests.post(
        f"{FEDAPAY_API_URL}/transactions",
        headers=headers,
        json=payload,
        timeout=30,
    )
    
    print(f"Status HTTP: {response.status_code}\n")
    
    data = response.json()
    print("Réponse complète:")
    print(json.dumps(data, indent=2))
    print("\n" + "=" * 70)
    
    if response.status_code in [200, 201]:
        print("Analyse:")
        print("=" * 70)
        
        # Vérifier différentes structures possibles
        transaction = None
        if "v1/transaction" in data:
            transaction = data["v1/transaction"]
            print("✓ Structure: v1/transaction")
        elif "transaction" in data:
            transaction = data["transaction"]
            print("✓ Structure: transaction")
        elif isinstance(data, dict):
            transaction = data
            print("✓ Structure: réponse directe")
            
        if transaction:
            print(f"  - ID: {transaction.get('id', 'N/A')}")
            print(f"  - Status: {transaction.get('status', 'N/A')}")
            print(f"  - Token: {transaction.get('token', 'MANQUANT')}")
            print(f"  - Mode: {transaction.get('mode', 'N/A')}")
            
            # Vérifier tous les champs pour trouver l'URL
            print("\n  Champs disponibles:")
            for key, value in transaction.items():
                if isinstance(value, (str, int, bool, type(None))):
                    print(f"    • {key}: {value}")
                    
            token = transaction.get('token')
            if token:
                print(f"\n✓ URL: https://checkout.fedapay.com/{token}")
            else:
                print("\n✗ PROBLÈME: Pas de token dans la réponse")
    else:
        print(f"✗ Erreur: {data.get('message', 'Erreur inconnue')}")
        
except Exception as e:
    print(f"✗ Exception: {e}")
    import traceback
    traceback.print_exc()

print("\n" + "=" * 70)
