#!/usr/bin/env python
"""
Script de test pour les fonctions de liaison parent-étudiant
Usage: python manage.py shell < test_link_cards.py
"""

print("=" * 60)
print("TEST: Fonctions de liaison parent-étudiant")
print("=" * 60)

from organizations.models import ParentProfile, StudentProfile, Family
from organizations.utils import (
    link_student_card_to_parent,
    link_family_students_to_parent,
    unlink_student_card_from_parent
)

# Test 1: Vérifier qu'on peut importer les fonctions
print("\n✅ Test 1: Import des fonctions - OK")

# Test 2: Compter les parents et étudiants
parent_count = ParentProfile.objects.count()
student_count = StudentProfile.objects.count()
print(f"\n📊 Statistiques:")
print(f"   Parents: {parent_count}")
print(f"   Étudiants: {student_count}")

# Test 3: Afficher un exemple de parent avec ses cartes
if parent_count > 0:
    parent = ParentProfile.objects.first()
    print(f"\n👤 Exemple de parent:")
    print(f"   Nom: {parent.full_name}")
    print(f"   Email: {parent.email}")
    print(f"   Cartes liées: {parent.card_accounts.count()}")

    if parent.card_accounts.exists():
        print(f"\n   📇 Cartes:")
        for card in parent.card_accounts.all()[:3]:  # Max 3 cartes pour l'exemple
            print(f"      - {card.card_number}: {card.holder_first_name} {card.holder_last_name} ({card.balance} FCFA)")

# Test 4: Afficher les familles
family_count = Family.objects.count()
print(f"\n👨‍👩‍👧‍👦 Familles: {family_count}")

if family_count > 0:
    family = Family.objects.first()
    print(f"\n   Exemple de famille: {family.name}")
    print(f"   Parents: {family.parents.count()}")
    print(f"   Étudiants: {family.students.count()}")

print("\n" + "=" * 60)
print("TESTS TERMINÉS")
print("=" * 60)

print("\n📖 Pour utiliser les fonctions de liaison, voir:")
print("   LINK_PARENT_STUDENT_CARDS.md")
print("\n💡 Exemples rapides:")
print("   # Lier un parent à un étudiant")
print("   parent = ParentProfile.objects.get(email='parent@example.com')")
print("   student = StudentProfile.objects.get(email='student@example.com')")
print("   link_student_card_to_parent(parent, student)")
print()
print("   # Lier tous les enfants d'une famille")
print("   link_family_students_to_parent(parent)")
print()
