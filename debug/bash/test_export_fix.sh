#!/bin/bash

echo "=========================================="
echo "Test du Fix d'Export des Credentials"
echo "=========================================="
echo ""

echo "1️⃣  Test du contexte TenantManager..."
python manage.py shell < verify_tenant_context.py

echo ""
echo "=========================================="
echo ""

echo "2️⃣  Test de la correction complète..."
python manage.py shell < test_tenant_fix.py

echo ""
echo "=========================================="
echo "Tests terminés!"
echo "=========================================="
