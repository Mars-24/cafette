#!/usr/bin/env python
"""
Script de test pour diagnostiquer l'intégration FedaPay
"""
import os
import sys
import django

# Setup Django
sys.path.insert(0, '/home/hermes/Workspace/contribution/Gerard/cafette')
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'core.settings')
django.setup()

import requests
import json
from decouple import config

# Configuration FedaPay
FEDAPAY_API_KEY = config("FEDAPAY_API_KEY")
FEDAPAY_ENVIRONMENT = config("FEDAPAY_ENVIRONMENT", default="sandbox")
FEDAPAY_API_URL = "https://api.fedapay.com/v1" if FEDAPAY_ENVIRONMENT == "live" else "https://sandbox-api.fedapay.com/v1"

print("=" * 60)
print("  Test de l'API FedaPay")
print("=" * 60)
print(f"Environnement: {FEDAPAY_ENVIRONMENT}")
print(f"API URL: {FEDAPAY_API_URL}")
print(f"API Key: {FEDAPAY_API_KEY[:10]}..." if FEDAPAY_API_KEY else "Non définie")
print("=" * 60)
print()

# Test 1: Créer une transaction de test
print("Test 1: Création d'une transaction de test...")
print("-" * 60)

headers = {
    "Authorization": f"Bearer {FEDAPAY_API_KEY}",
    "Content-Type": "application/json",
    "Accept": "application/json",
}

payload = {
    "description": "Test recharge carte",
    "amount": 500,
    "currency": {
        "iso": "XOF"
    },
    "mode": "mtn",  # Test avec TMoney
    "callback_url": "https://example.com/callback",
    "customer": {
        "firstname": "Test",
        "lastname": "User",
        "email": "test@example.com",
        "phone_number": {
            "number": "+22997000000",
            "country": "bj"
        }
    },
    "custom_metadata": {
        "test": "true"
    }
}

print("Payload envoyé:")
print(json.dumps(payload, indent=2))
print()

try:
    response = requests.post(
        f"{FEDAPAY_API_URL}/transactions",
        headers=headers,
        json=payload,
        timeout=30,
    )
    
    print(f"Status Code: {response.status_code}")
    print()
    
    if response.status_code == 200 or response.status_code == 201:
        data = response.json()
        print("Réponse complète de FedaPay:")
        print(json.dumps(data, indent=2))
        print()
        
        # Analyser la structure de la réponse
        print("Analyse de la réponse:")
        print("-" * 60)
        
        if "v1/transaction" in data:
            transaction = data["v1/transaction"]
            print(f"✓ Transaction ID: {transaction.get('id')}")
            print(f"✓ Status: {transaction.get('status')}")
            print(f"✓ Token: {transaction.get('token')}")
            print(f"✓ Amount: {transaction.get('amount')}")
            print(f"✓ Mode: {transaction.get('mode')}")
            
            token = transaction.get('token')
            if token:
                checkout_url = f"https://checkout.fedapay.com/{token}"
                print(f"✓ URL de paiement générée: {checkout_url}")
            else:
                print("✗ PROBLÈME: Aucun token dans la réponse")
                print("  Les champs disponibles sont:")
                for key in transaction.keys():
                    print(f"    - {key}: {transaction[key]}")
        else:
            print("✗ PROBLÈME: Structure de réponse inattendue")
            print("  Clés disponibles:", list(data.keys()))
            
    else:
        print(f"✗ Erreur HTTP {response.status_code}")
        print("Réponse:")
        try:
            error_data = response.json()
            print(json.dumps(error_data, indent=2))
        except:
            print(response.text)
            
except requests.exceptions.RequestException as e:
    print(f"✗ Erreur de connexion: {e}")
    if hasattr(e, 'response') and e.response is not None:
        print("Détails de l'erreur:")
        try:
            print(json.dumps(e.response.json(), indent=2))
        except:
            print(e.response.text)

print()
print("=" * 60)
print("Fin du test")
print("=" * 60)
