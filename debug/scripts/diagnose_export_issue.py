#!/usr/bin/env python
"""
Diagnostic complet pour le problème d'export des credentials parents
Usage: python manage.py shell < diagnose_export_issue.py
"""

print("=" * 80)
print("DIAGNOSTIC: Export Credentials Parents")
print("=" * 80)

from organizations.models import ParentProfile, StudentProfile, Family, ParentAccountCredential
from cards.models import CardAccount

# 1. Vérifier les données de base
print("\n📊 DONNÉES DE BASE\n")

families_count = Family.objects.count()
parents_count = ParentProfile.objects.count()
students_count = StudentProfile.objects.count()
credentials_count = ParentAccountCredential.objects.count()
cards_count = CardAccount.objects.count()

print(f"Familles: {families_count}")
print(f"Parents: {parents_count}")
print(f"Étudiants: {students_count}")
print(f"Credentials Parents: {credentials_count}")
print(f"Cartes: {cards_count}")

# 2. Vérifier les credentials
if credentials_count > 0:
    print("\n" + "=" * 80)
    print("CREDENTIALS PARENTS")
    print("=" * 80)

    for idx, cred in enumerate(ParentAccountCredential.objects.all()[:5], 1):
        print(f"\n[{idx}] Credential: {cred.identifier}")
        print(f"    Parent: {cred.parent if cred.parent else '❌ PAS DE PARENT LIÉ'}")

        if cred.parent:
            parent = cred.parent
            print(f"    Nom: {parent.full_name}")
            print(f"    Email: {parent.email}")

            # Vérifier les familles
            families = parent.families.all()
            print(f"    Familles: {families.count()}")

            if families.count() == 0:
                print(f"    ⚠️  PROBLÈME: Parent sans famille!")
                continue

            # Vérifier les enfants
            total_children = 0
            children_with_cards = 0

            for family in families:
                students = family.students.all()
                total_children += students.count()

                for student in students:
                    if hasattr(student, 'card_account') and student.card_account:
                        children_with_cards += 1

            print(f"    Enfants: {total_children} (dont {children_with_cards} avec carte)")

            if total_children == 0:
                print(f"    ⚠️  PROBLÈME: Famille(s) sans enfants!")
            elif children_with_cards == 0:
                print(f"    ⚠️  PROBLÈME: Aucun enfant n'a de carte!")

# 3. Test de la fonction de génération
if credentials_count > 0:
    print("\n" + "=" * 80)
    print("TEST DE GÉNÉRATION")
    print("=" * 80)

    cred = ParentAccountCredential.objects.first()
    if cred and cred.parent:
        parent = cred.parent

        print(f"\n🧪 Test avec: {parent.full_name}")

        # Simuler children_data
        children_data = []
        families = parent.families.all()

        print(f"   Familles: {families.count()}")

        for family in families:
            students = family.students.all()
            print(f"   Famille '{family.name}': {students.count()} étudiant(s)")

            for student in students:
                print(f"      - {student.full_name}", end='')

                if hasattr(student, 'card_account') and student.card_account:
                    card = student.card_account
                    print(f" ✅ Carte: {card.formatted_card_number}")

                    # Tester la propriété full_name
                    try:
                        name = student.full_name  # Sans parenthèses
                        children_data.append({
                            'name': name,
                            'card_number': card.formatted_card_number
                        })
                    except Exception as e:
                        print(f" ❌ ERREUR lors de l'accès à full_name: {e}")
                else:
                    print(f" ⚠️  Pas de carte")

        print(f"\n   ✅ children_data: {len(children_data)} enfant(s)")

        for child in children_data:
            print(f"      • {child['name']} | {child['card_number']}")

        if len(children_data) == 0 and families.count() > 0:
            print(f"\n   ❌ PROBLÈME IDENTIFIÉ: Familles présentes mais children_data vide!")
            print(f"      Causes possibles:")
            print(f"      1. Les étudiants n'ont pas de card_account")
            print(f"      2. Erreur dans l'accès à student.full_name")

# 4. Recommandations
print("\n" + "=" * 80)
print("RECOMMANDATIONS")
print("=" * 80)

if credentials_count == 0:
    print("\n⚠️  Aucun credential parent trouvé!")
    print("   Action: Créer des credentials avec la commande:")
    print("   python manage.py shell")
    print("   >>> from organizations.views import create_parent_accounts")

elif parents_count == 0:
    print("\n⚠️  Aucun parent trouvé!")
    print("   Action: Créer des profils parents d'abord")

elif families_count == 0:
    print("\n⚠️  Aucune famille trouvée!")
    print("   Action: Créer des familles et assigner des parents et étudiants")

else:
    # Vérifier les parents sans famille
    parents_without_family = 0
    for parent in ParentProfile.objects.all():
        if parent.families.count() == 0:
            parents_without_family += 1

    if parents_without_family > 0:
        print(f"\n⚠️  {parents_without_family} parent(s) sans famille!")
        print(f"   Action: Assigner ces parents à des familles")

    # Vérifier les familles sans enfants
    families_without_students = 0
    for family in Family.objects.all():
        if family.students.count() == 0:
            families_without_students += 1

    if families_without_students > 0:
        print(f"\n⚠️  {families_without_students} famille(s) sans enfants!")
        print(f"   Action: Ajouter des étudiants aux familles")

    # Vérifier les étudiants sans carte
    students_without_card = 0
    for student in StudentProfile.objects.all():
        if not (hasattr(student, 'card_account') and student.card_account):
            students_without_card += 1

    if students_without_card > 0:
        print(f"\n⚠️  {students_without_card} étudiant(s) sans carte!")
        print(f"   Action: Créer des CardAccount pour ces étudiants")

    if parents_without_family == 0 and families_without_students == 0 and students_without_card == 0:
        print("\n✅ Toutes les données semblent correctes!")
        print("   Le problème devrait être résolu avec la correction de full_name()")

print("\n" + "=" * 80)
print("FIN DU DIAGNOSTIC")
print("=" * 80)
