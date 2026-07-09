#!/bin/bash
# Script de vérification de l'intégration FedaPay avec TMoney et Moov

echo "=========================================="
echo "  Vérification de l'intégration FedaPay  "
echo "=========================================="
echo ""

# Couleurs
GREEN='\033[0;32m'
RED='\033[0;31m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

# Compteurs
PASS=0
FAIL=0

# Fonction de test
test_check() {
    if [ $? -eq 0 ]; then
        echo -e "${GREEN}✓ PASS${NC}: $1"
        ((PASS++))
    else
        echo -e "${RED}✗ FAIL${NC}: $1"
        ((FAIL++))
    fi
}

echo "1. Vérification des variables d'environnement..."
grep -q "FEDAPAY_API_KEY" .env 2>/dev/null
test_check "FEDAPAY_API_KEY présente dans .env"

grep -q "FEDAPAY_PUBLIC_KEY" .env 2>/dev/null
test_check "FEDAPAY_PUBLIC_KEY présente dans .env"

grep -q "FEDAPAY_ENVIRONMENT" .env 2>/dev/null
test_check "FEDAPAY_ENVIRONMENT présente dans .env"

echo ""
echo "2. Vérification du template - Options de paiement"

# Vérifier que TMoney est présent
grep -q "initiatePayment('tmoney')" cards/templates/card_recharge/recharge_as_parent.html
test_check "Option TMoney présente dans le template"

# Vérifier que Moov est présent
grep -q "initiatePayment('moov')" cards/templates/card_recharge/recharge_as_parent.html
test_check "Option Moov Money présente dans le template"

# Vérifier que FedaPay comme option directe n'existe plus
if grep -q "initiatePayment('fedapay')" cards/templates/card_recharge/recharge_as_parent.html; then
    echo -e "${RED}✗ FAIL${NC}: FedaPay ne devrait pas être une option de paiement directe"
    ((FAIL++))
else
    echo -e "${GREEN}✓ PASS${NC}: FedaPay n'est plus une option de paiement directe"
    ((PASS++))
fi

echo ""
echo "3. Vérification du JavaScript"

# Vérifier que la fonction initiateFedaPayPayment accepte paymentMethod
grep -q "function initiateFedaPayPayment(cardAccountId, amount, paymentMethod)" cards/templates/card_recharge/recharge_as_parent.html
test_check "Fonction initiateFedaPayPayment accepte le paramètre paymentMethod"

# Vérifier que payment_method est envoyé dans le payload
grep -q "payment_method: paymentMethod" cards/templates/card_recharge/recharge_as_parent.html
test_check "payment_method envoyé dans le payload AJAX"

echo ""
echo "4. Vérification du backend (views.py)"

# Vérifier que create_fedapay_recharge accepte payment_method
grep -q "payment_method = data.get(\"payment_method\"" cards/views.py
test_check "create_fedapay_recharge extrait payment_method"

# Vérifier que create_fedapay_recharge_for_api accepte payment_method
grep -q "def create_fedapay_recharge_for_api(card_account, amount, payment_method=" cards/views.py
test_check "create_fedapay_recharge_for_api accepte payment_method"

# Vérifier que le mode FedaPay est configuré
grep -q "\"mode\": fedapay_mode" cards/views.py
test_check "Mode de paiement envoyé à l'API FedaPay"

# Vérifier le mapping des modes
grep -q "mode_mapping = {" cards/views.py
test_check "Mapping des modes (tmoney->mtn, moov->moov)"

echo ""
echo "5. Vérification des routes"
grep -q "fedapay" cards/urls.py
test_check "Routes FedaPay configurées"

echo ""
echo "=========================================="
echo "  Résumé des tests                       "
echo "=========================================="
echo -e "${GREEN}Tests réussis: $PASS${NC}"
echo -e "${RED}Tests échoués: $FAIL${NC}"
echo ""

if [ $FAIL -eq 0 ]; then
    echo -e "${GREEN}✓ Tous les tests sont passés !${NC}"
    echo ""
    echo "Configuration correcte :"
    echo "  ✓ TMoney et Moov Money visibles comme options"
    echo "  ✓ FedaPay utilisé en arrière-plan"
    echo "  ✓ Choix de l'utilisateur transmis à FedaPay via le paramètre 'mode'"
    echo ""
    echo "Prochaines étapes:"
    echo "  1. Démarrer le serveur: python manage.py runserver"
    echo "  2. Se connecter en tant que parent"
    echo "  3. Tester la recharge avec TMoney ou Moov Money"
    exit 0
else
    echo -e "${RED}✗ Certains tests ont échoué${NC}"
    echo ""
    echo "Fichiers à vérifier :"
    echo "  - cards/templates/card_recharge/recharge_as_parent.html"
    echo "  - cards/views.py"
    echo "  - .env (variables FedaPay)"
    exit 1
fi
