#!/bin/bash

echo "============================================================"
echo "  Vérification du changement de pays vers Togo"
echo "============================================================"
echo ""

GREEN='\033[0;32m'
NC='\033[0m'

echo "Recherche du code pays dans views.py..."
echo ""

if grep -q '"country": "tg"' cards/views.py; then
    echo -e "${GREEN}✓${NC} Pays modifié vers Togo (tg)"
    echo ""
    echo "Configuration FedaPay:"
    echo "  • Pays: Togo (TG)"
    echo "  • TMoney: Mode 'mtn' pour FedaPay"
    echo "  • Moov Money: Mode 'moov' pour FedaPay"
    echo ""
else
    echo "✗ Le pays n'a pas été modifié"
fi

echo "============================================================"
echo "  Informations Togo"
echo "============================================================"
echo ""
echo "Code pays: TG"
echo "Indicatif téléphonique: +228"
echo "Devise: XOF (Franc CFA)"
echo ""
echo "Opérateurs Mobile Money au Togo:"
echo "  • TMoney (Togocom)"
echo "  • Moov Money (Moov Africa)"
echo ""
echo "============================================================"
