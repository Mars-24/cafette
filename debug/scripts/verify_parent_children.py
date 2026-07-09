#!/usr/bin/env python
"""
Script de test pour vérifier que les parents voient bien leurs enfants
Usage: python manage.py shell < verify_parent_children.py
"""

print("=" * 80)
print("TEST: Vérification des enfants dans les exports parents")
print("=" * 80)

from organizations.models import ParentProfile, StudentProfile, Family
from cards.models import CardAccount

# Test 1: Compter les parents
parent_count = ParentProfile.objects.count()
print(f"\n📊 Total parents: {parent_count}")

if parent_count == 0:
    print("⚠️  Aucun parent trouvé dans la base de données")
    exit()

# Test 2: Vérifier les relations pour chaque parent
print("\n" + "=" * 80)
print("VÉRIFICATION DES RELATIONS PARENT-ENFANT")
print("=" * 80)

for idx, parent in enumerate(ParentProfile.objects.all()[:10], 1):  # Limiter à 10 premiers
    print(f"\n[{idx}] 👤 Parent: {parent.full_name} ({parent.email})")

    # Vérifier les familles
    families = parent.families.all()
    print(f"    Familles: {families.count()}")

    if families.count() == 0:
        print(f"    ⚠️  Pas de famille associée!")
        continue

    # Pour chaque famille, lister les enfants
    total_children = 0
    children_with_cards = 0

    for family in families:
        print(f"\n    📋 Famille: {family.name}")
        students = family.students.all()
        print(f"       Étudiants: {students.count()}")

        for student in students:
            total_children += 1
            print(f"       👦 {student.full_name}", end='')

            # Vérifier la carte
            if hasattr(student, 'card_account') and student.card_account:
                card = student.card_account
                children_with_cards += 1
                print(f" ✅ Carte: {card.formatted_card_number}")
            else:
                print(f" ❌ PAS DE CARTE")

    print(f"\n    📊 Résumé: {total_children} enfant(s), {children_with_cards} avec carte")

# Test 3: Test de la fonction de génération
print("\n" + "=" * 80)
print("TEST DE LA FONCTION FULL_NAME")
print("=" * 80)

sample_student = StudentProfile.objects.first()
if sample_student:
    print(f"\n✅ Test student.full_name:")
    print(f"   Type: {type(sample_student.full_name)}")
    print(f"   Valeur: {sample_student.full_name}")

    # Vérifier l'erreur précédente
    try:
        result = sample_student.full_name()
        print(f"   ❌ student.full_name() fonctionne (ne devrait pas!)")
    except TypeError as e:
        print(f"   ✅ student.full_name() génère une erreur (attendu): {e}")

# Test 4: Simuler la génération de children_data
print("\n" + "=" * 80)
print("SIMULATION DE CHILDREN_DATA")
print("=" * 80)

sample_parent = ParentProfile.objects.first()
if sample_parent:
    print(f"\n👤 Parent: {sample_parent.full_name}")

    children_data = []
    families = sample_parent.families.all()

    for family in families:
        students = family.students.all()
        for student in students:
            if hasattr(student, 'card_account') and student.card_account:
                card = student.card_account
                children_data.append({
                    'name': student.full_name,  # CORRECTION: sans parenthèses
                    'card_number': card.formatted_card_number
                })

    print(f"\n✅ children_data généré avec succès:")
    print(f"   Nombre d'enfants: {len(children_data)}")

    for child in children_data:
        print(f"   - {child['name']} | {child['card_number']}")

    if len(children_data) == 0:
        print(f"\n⚠️  Aucun enfant avec carte trouvé pour ce parent!")
        print(f"   Familles: {families.count()}")
        for family in families:
            print(f"     - {family.name}: {family.students.count()} étudiant(s)")

print("\n" + "=" * 80)
print("TESTS TERMINÉS")
print("=" * 80)
