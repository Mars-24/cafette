#!/bin/bash

echo "=========================================="
echo "Fix: Association StudentProfile ↔ CardAccount"
echo "=========================================="
echo ""

echo "Étape 1: Diagnostic"
echo "=========================================="
python manage.py shell < check_student_cards.py

echo ""
echo ""
echo "Étape 2: Liaison des cartes existantes"
echo "=========================================="
echo "Appuyez sur Entrée pour continuer..."
read

python manage.py shell < link_student_cards.py

echo ""
echo ""
echo "Étape 3: Création de cartes pour les étudiants restants"
echo "=========================================="
echo "⚠️  ATTENTION: Cette étape va CRÉER de nouvelles cartes"
echo "Appuyez sur Entrée pour continuer (ou Ctrl+C pour annuler)..."
read

python manage.py shell < create_student_cards.py

echo ""
echo "=========================================="
echo "Processus terminé!"
echo "=========================================="
echo ""
echo "Pour appliquer les changements:"
echo "1. Éditez link_student_cards.py et mettez DRY_RUN = False"
echo "2. Éditez create_student_cards.py et mettez DRY_RUN = False"
echo "3. Relancez ce script"
