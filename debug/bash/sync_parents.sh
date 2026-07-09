#!/bin/bash

# Script de synchronisation des liaisons Parent-Carte
# Usage: ./sync_parents.sh [option]

set -e  # Arrêter en cas d'erreur

# Couleurs
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

# Fonction d'affichage
print_header() {
    echo -e "${BLUE}═══════════════════════════════════════════════════════════════${NC}"
    echo -e "${BLUE}  $1${NC}"
    echo -e "${BLUE}═══════════════════════════════════════════════════════════════${NC}"
}

print_success() {
    echo -e "${GREEN}✅ $1${NC}"
}

print_warning() {
    echo -e "${YELLOW}⚠️  $1${NC}"
}

print_error() {
    echo -e "${RED}❌ $1${NC}"
}

# Vérifier que nous sommes dans le bon répertoire
if [ ! -f "manage.py" ]; then
    print_error "Ce script doit être exécuté depuis le répertoire racine du projet (où se trouve manage.py)"
    exit 1
fi

# Activer l'environnement virtuel si disponible
if [ -d "venv" ]; then
    print_success "Activation de l'environnement virtuel..."
    source venv/bin/activate
fi

# Menu principal
if [ "$#" -eq 0 ]; then
    print_header "SYNCHRONISATION PARENT-CARTE"
    echo ""
    echo "Choisissez une option:"
    echo ""
    echo "  1) sync      - Synchroniser toutes les familles (RECOMMANDÉ)"
    echo "  2) test      - Tester les fonctions de liaison"
    echo "  3) batch     - Liaison en masse de tous les parents"
    echo "  4) verify    - Vérifier l'état des liaisons"
    echo "  5) help      - Afficher l'aide complète"
    echo ""
    read -p "Votre choix (1-5): " choice
    echo ""
else
    choice=$1
fi

case $choice in
    1|sync)
        print_header "SYNCHRONISATION DES FAMILLES"
        print_warning "Cette opération va lier tous les parents aux cartes de leurs enfants"
        echo ""
        read -p "Continuer? (o/N): " confirm
        if [ "$confirm" = "o" ] || [ "$confirm" = "O" ]; then
            python manage.py shell < sync_family_cards.py
            print_success "Synchronisation terminée!"
        else
            print_warning "Opération annulée"
        fi
        ;;

    2|test)
        print_header "TEST DES FONCTIONS DE LIAISON"
        python manage.py shell < test_link_cards.py
        ;;

    3|batch)
        print_header "LIAISON EN MASSE (MODE BATCH)"
        print_warning "Cette opération peut prendre du temps..."
        echo ""
        read -p "Mode DRY RUN (simulation)? (o/N): " dryrun
        if [ "$dryrun" = "o" ] || [ "$dryrun" = "O" ]; then
            print_warning "Mode SIMULATION - Aucune modification ne sera effectuée"
        fi
        python manage.py shell < batch_link_all_parents.py
        ;;

    4|verify)
        print_header "VÉRIFICATION DES LIAISONS"
        python manage.py shell << 'EOF'
from organizations.models import ParentProfile, StudentProfile, Family
from cards.models import CardAccount
from django.db.models import Count

print("\n📊 STATISTIQUES\n")
print(f"Familles: {Family.objects.count()}")
print(f"Parents: {ParentProfile.objects.count()}")
print(f"Étudiants: {StudentProfile.objects.count()}")
print(f"Cartes: {CardAccount.objects.count()}")

parents_with_cards = ParentProfile.objects.annotate(
    c=Count('card_accounts')
).filter(c__gt=0).count()

print(f"\n✅ Parents avec cartes: {parents_with_cards}")

students_without_cards = StudentProfile.objects.filter(
    card_account__isnull=True
).count()

if students_without_cards > 0:
    print(f"⚠️  Étudiants sans carte: {students_without_cards}")

parents_without_cards = ParentProfile.objects.annotate(
    c=Count('card_accounts')
).filter(c=0).count()

if parents_without_cards > 0:
    print(f"⚠️  Parents sans carte: {parents_without_cards}")

print("")
EOF
        ;;

    5|help)
        print_header "AIDE - SYNCHRONISATION PARENT-CARTE"
        echo ""
        echo "📚 Documentation disponible:"
        echo ""
        echo "  • QUICK_START_PARENT_CARDS.md      - Démarrage rapide"
        echo "  • SYNC_FAMILY_CARDS_GUIDE.md       - Guide de synchronisation"
        echo "  • LINK_PARENT_STUDENT_CARDS.md     - Documentation complète"
        echo "  • EXAMPLES_PARENT_CARDS.md         - Exemples pratiques"
        echo "  • PARENT_CARDS_SUMMARY.md          - Résumé complet"
        echo ""
        echo "🚀 Commandes rapides:"
        echo ""
        echo "  ./sync_parents.sh sync             - Synchroniser les familles"
        echo "  ./sync_parents.sh test             - Tester les fonctions"
        echo "  ./sync_parents.sh verify           - Vérifier l'état"
        echo ""
        echo "💡 Dans le shell Django:"
        echo ""
        echo "  python manage.py shell"
        echo ""
        echo "  >>> from organizations.utils import link_student_card_to_parent"
        echo "  >>> from organizations.models import ParentProfile, StudentProfile"
        echo "  >>> parent = ParentProfile.objects.get(email='...')"
        echo "  >>> student = StudentProfile.objects.get(email='...')"
        echo "  >>> link_student_card_to_parent(parent, student)"
        echo ""
        ;;

    *)
        print_error "Option invalide: $choice"
        echo ""
        echo "Usage: $0 [sync|test|batch|verify|help]"
        exit 1
        ;;
esac

echo ""
print_success "Script terminé"
