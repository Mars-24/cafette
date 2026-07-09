#!/usr/bin/env python
"""
Script pour synchroniser les card_accounts des enfants avec leurs parents via les familles.
Pour chaque famille, ce script:
1. Récupère tous les parents de la famille
2. Récupère tous les étudiants de la famille
3. Ajoute les card_accounts des étudiants au champ card_accounts de chaque parent

Usage: python manage.py shell < sync_family_cards.py
"""

print("=" * 80)
print("SYNCHRONISATION: Familles -> Parents -> Card Accounts des enfants")
print("=" * 80)

from organizations.models import Family, ParentProfile, StudentProfile
from cards.models import CardAccount
from django.db.models import Count

# Statistiques
stats = {
    'families_processed': 0,
    'families_with_parents': 0,
    'families_with_students': 0,
    'parents_updated': 0,
    'cards_linked': 0,
    'cards_already_linked': 0,
    'students_without_card': 0,
}

# Récupérer toutes les familles
families = Family.objects.all()
total_families = families.count()

print(f"\n📊 Total de familles: {total_families}")

if total_families == 0:
    print("\n⚠️  Aucune famille trouvée. Script terminé.")
    exit()

print("\n" + "=" * 80)
print("TRAITEMENT DES FAMILLES")
print("=" * 80)

# Traiter chaque famille
for idx, family in enumerate(families, 1):
    print(f"\n[{idx}/{total_families}] 👨‍👩‍👧‍👦 Famille: {family.name}")
    stats['families_processed'] += 1

    # Récupérer les parents de cette famille
    parents = family.parents.all()
    parents_count = parents.count()

    # Récupérer les étudiants de cette famille
    students = family.students.all()
    students_count = students.count()

    print(f"   Parents: {parents_count}")
    print(f"   Étudiants: {students_count}")

    # Si pas de parents, passer à la famille suivante
    if parents_count == 0:
        print(f"   ⚠️  Aucun parent dans cette famille - ignoré")
        continue

    stats['families_with_parents'] += 1

    # Si pas d'étudiants, passer à la famille suivante
    if students_count == 0:
        print(f"   ⚠️  Aucun étudiant dans cette famille - ignoré")
        continue

    stats['families_with_students'] += 1

    # Collecter les card_accounts des étudiants
    student_cards = []
    students_without_card = []

    for student in students:
        try:
            # Vérifier si l'étudiant a une carte
            if hasattr(student, 'card_account') and student.card_account:
                card = student.card_account
                student_cards.append({
                    'student': student,
                    'card': card
                })
            else:
                students_without_card.append(student.full_name)
        except CardAccount.DoesNotExist:
            students_without_card.append(student.full_name)

    # Afficher les étudiants sans carte
    if students_without_card:
        print(f"\n   ⚠️  {len(students_without_card)} étudiant(s) sans carte:")
        for name in students_without_card:
            print(f"      • {name}")
        stats['students_without_card'] += len(students_without_card)

    # Si aucune carte à lier
    if not student_cards:
        print(f"   ⚠️  Aucune carte à lier")
        continue

    print(f"\n   📇 {len(student_cards)} carte(s) à lier:")
    for item in student_cards:
        print(f"      • {item['student'].full_name} - {item['card'].card_number}")

    # Lier les cartes à chaque parent
    print(f"\n   👥 Liaison aux parents:")
    for parent in parents:
        parent_updated = False
        cards_linked_for_parent = 0
        cards_already_linked_for_parent = 0

        for item in student_cards:
            card = item['card']
            student = item['student']

            # Vérifier si la carte est déjà liée au parent
            if parent.card_accounts.filter(id=card.id).exists():
                cards_already_linked_for_parent += 1
                stats['cards_already_linked'] += 1
            else:
                # Lier la carte au parent
                parent.card_accounts.add(card)
                cards_linked_for_parent += 1
                stats['cards_linked'] += 1
                parent_updated = True

        # Afficher le résumé pour ce parent
        if parent_updated:
            stats['parents_updated'] += 1
            print(f"      ✅ {parent.full_name} ({parent.email})")
            print(f"         Nouvelles cartes: {cards_linked_for_parent}")
            if cards_already_linked_for_parent > 0:
                print(f"         Déjà liées: {cards_already_linked_for_parent}")
        else:
            print(f"      ℹ️  {parent.full_name} - toutes les cartes déjà liées")

# Résumé final
print("\n" + "=" * 80)
print("📊 RÉSUMÉ FINAL")
print("=" * 80)

print(f"\n👨‍👩‍👧‍👦 Familles:")
print(f"   Total traitées: {stats['families_processed']}")
print(f"   Avec parents: {stats['families_with_parents']}")
print(f"   Avec étudiants: {stats['families_with_students']}")

print(f"\n👥 Parents:")
print(f"   Mis à jour: {stats['parents_updated']}")

print(f"\n📇 Cartes:")
print(f"   ✅ Nouvellement liées: {stats['cards_linked']}")
print(f"   ℹ️  Déjà liées: {stats['cards_already_linked']}")
print(f"   Total liens créés/vérifiés: {stats['cards_linked'] + stats['cards_already_linked']}")

print(f"\n⚠️  Étudiants:")
print(f"   Sans carte: {stats['students_without_card']}")

# Vérification finale - afficher quelques exemples
print("\n" + "=" * 80)
print("🔍 VÉRIFICATION - Exemples de parents avec leurs cartes")
print("=" * 80)

sample_parents = ParentProfile.objects.annotate(
    card_count=Count('card_accounts')
).filter(card_count__gt=0)[:5]

for parent in sample_parents:
    print(f"\n👤 {parent.full_name} ({parent.email})")
    print(f"   Cartes liées: {parent.card_accounts.count()}")

    for card in parent.card_accounts.all():
        print(f"      📇 {card.card_number} - {card.holder_first_name} {card.holder_last_name} ({card.balance} FCFA)")

print("\n" + "=" * 80)
print("✅ SYNCHRONISATION TERMINÉE")
print("=" * 80)

# Message final
if stats['cards_linked'] > 0:
    print(f"\n✅ SUCCÈS: {stats['cards_linked']} nouvelle(s) liaison(s) créée(s)")
    print(f"   {stats['parents_updated']} parent(s) mis à jour")
elif stats['cards_already_linked'] > 0:
    print(f"\n✅ INFO: Toutes les cartes étaient déjà liées ({stats['cards_already_linked']})")
else:
    print(f"\n⚠️  ATTENTION: Aucune carte n'a pu être liée")
    if stats['students_without_card'] > 0:
        print(f"   {stats['students_without_card']} étudiant(s) sans carte trouvé(s)")

print("\n" + "=" * 80 + "\n")
