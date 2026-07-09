#!/usr/bin/env python
"""
Lier les CardAccount aux StudentProfile
Usage: python manage.py shell < link_student_cards.py
"""

print("=" * 80)
print("LIAISON: StudentProfile ↔ CardAccount")
print("=" * 80)

from organizations.models import StudentProfile
from cards.models import CardAccount
from django.db import transaction
from django.db.models import Q

# Mode DRY_RUN - Passer à False pour appliquer les changements
DRY_RUN = True

if DRY_RUN:
    print("\n⚠️  MODE DRY RUN - Aucune modification ne sera appliquée")
    print("   Pour appliquer les changements, éditer le script et mettre DRY_RUN = False\n")
else:
    print("\n🔥 MODE RÉEL - Les modifications seront appliquées!\n")

# Statistiques
stats = {
    'students_without_card': 0,
    'cards_without_student': 0,
    'matched_by_user_id': 0,
    'matched_by_name_email': 0,
    'matched_by_student_id': 0,
    'created_cards': 0,
    'errors': 0
}

# 1. Liaison via user_id (le plus fiable)
print("=" * 80)
print("ÉTAPE 1: Liaison via user_id")
print("=" * 80)

students_no_card = StudentProfile.objects.filter(card_account__isnull=True, user__isnull=False)
stats['students_without_card'] = students_no_card.count()

print(f"\nÉtudiants sans carte avec user: {students_no_card.count()}")

for student in students_no_card[:100]:  # Limiter à 100 pour le test
    # Chercher une carte avec le même user_id
    card = CardAccount.objects.filter(
        user=student.user,
        holder_type='student'
    ).first()

    if card:
        # Vérifier que la carte n'est pas déjà liée à un autre étudiant
        existing_student = StudentProfile.objects.filter(card_account=card).first()

        if not existing_student:
            print(f"   ✅ Match user_id: {student.last_name} {student.first_name} → {card.card_number}")

            if not DRY_RUN:
                student.card_account = card
                student.save(update_fields=['card_account'])

            stats['matched_by_user_id'] += 1
        else:
            print(f"   ⚠️  Carte {card.card_number} déjà liée à {existing_student.last_name}")

# 2. Liaison via nom + email (si pas de user_id)
print("\n" + "=" * 80)
print("ÉTAPE 2: Liaison via nom + email")
print("=" * 80)

students_no_card_no_user = StudentProfile.objects.filter(
    card_account__isnull=True
).exclude(
    first_name__isnull=True
).exclude(
    last_name__isnull=True
)

print(f"\nÉtudiants sans carte (avec nom): {students_no_card_no_user.count()}")

for student in students_no_card_no_user[:100]:
    # Chercher une carte avec le même nom
    cards = CardAccount.objects.filter(
        holder_type='student',
        holder_first_name__iexact=student.first_name,
        holder_last_name__iexact=student.last_name
    )

    # Si email disponible, affiner
    if student.email:
        cards = cards.filter(Q(user__email__iexact=student.email) | Q(user__isnull=True))

    card = cards.first()

    if card:
        # Vérifier que la carte n'est pas déjà liée
        existing_student = StudentProfile.objects.filter(card_account=card).first()

        if not existing_student:
            print(f"   ✅ Match nom: {student.last_name} {student.first_name} → {card.card_number}")

            if not DRY_RUN:
                student.card_account = card
                student.save(update_fields=['card_account'])

            stats['matched_by_name_email'] += 1

# 3. Liaison via student_id
print("\n" + "=" * 80)
print("ÉTAPE 3: Liaison via student_id")
print("=" * 80)

students_with_id = StudentProfile.objects.filter(
    card_account__isnull=True,
    student_id__isnull=False
).exclude(student_id='')

print(f"\nÉtudiants sans carte (avec student_id): {students_with_id.count()}")

for student in students_with_id[:100]:
    # Chercher une carte via custom lookup (si vous avez un champ lié au student_id)
    # Pour l'instant, on skip cette étape
    pass

# 4. Créer des cartes pour les étudiants restants
print("\n" + "=" * 80)
print("ÉTAPE 4: Créer des cartes pour les étudiants sans carte")
print("=" * 80)

students_still_no_card = StudentProfile.objects.filter(card_account__isnull=True)
print(f"\nÉtudiants toujours sans carte: {students_still_no_card.count()}")

print("\n⚠️  Création de cartes nécessite:")
print("   - Organisation de l'étudiant")
print("   - Génération de card_number unique")
print("   - Configuration initiale (balance, status, etc.)")
print("\n   → Utiliser un script dédié ou l'interface admin pour créer les cartes")

# 5. Résumé
print("\n" + "=" * 80)
print("RÉSUMÉ")
print("=" * 80)

print(f"""
Statistiques:
   Étudiants sans carte (départ): {stats['students_without_card']}

   Liaisons effectuées:
      Via user_id: {stats['matched_by_user_id']}
      Via nom + email: {stats['matched_by_name_email']}
      Via student_id: {stats['matched_by_student_id']}

   Total lié: {stats['matched_by_user_id'] + stats['matched_by_name_email'] + stats['matched_by_student_id']}

   Cartes créées: {stats['created_cards']}
   Erreurs: {stats['errors']}
""")

# Vérification finale
students_still_no_card_count = StudentProfile.objects.filter(card_account__isnull=True).count()
print(f"Étudiants sans carte (restants): {students_still_no_card_count}")

if DRY_RUN:
    print("\n⚠️  RAPPEL: Mode DRY RUN - Aucune modification appliquée")
    print("   Pour appliquer: éditer le script et mettre DRY_RUN = False")
else:
    print("\n✅ Modifications appliquées!")

print("\n" + "=" * 80)
print("FIN")
print("=" * 80)
