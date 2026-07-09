#!/usr/bin/env python
"""
Créer des CardAccount pour les StudentProfile qui n'en ont pas
Usage: python manage.py shell < create_student_cards.py
"""

print("=" * 80)
print("CRÉATION: CardAccount pour StudentProfile")
print("=" * 80)

from organizations.models import StudentProfile, Organization
from cards.models import CardAccount
from django.db import transaction

# Mode DRY_RUN - Passer à False pour appliquer les changements
DRY_RUN = True

if DRY_RUN:
    print("\n⚠️  MODE DRY RUN - Aucune carte ne sera créée")
    print("   Pour créer les cartes, éditer le script et mettre DRY_RUN = False\n")
else:
    print("\n🔥 MODE RÉEL - Les cartes seront créées!\n")

# Statistiques
stats = {
    'students_no_card': 0,
    'students_no_org': 0,
    'cards_created': 0,
    'errors': 0,
    'errors_list': []
}

# 1. Lister les étudiants sans carte
students_no_card = StudentProfile.objects.filter(card_account__isnull=True).select_related('organization')

stats['students_no_card'] = students_no_card.count()

print(f"📊 Étudiants sans carte: {stats['students_no_card']}\n")

if stats['students_no_card'] == 0:
    print("✅ Tous les étudiants ont déjà une carte!")
    exit()

# 2. Grouper par organisation
print("=" * 80)
print("CRÉATION DES CARTES")
print("=" * 80)
holder_type = "student"
type_code = "EL"
for student in students_no_card[:100]:  # Limiter pour le test
    try:
        # Vérifier que l'étudiant a une organisation
        if not student.organization:
            print(f"   ⚠️  {student.last_name} {student.first_name}: Pas d'organisation")
            stats['students_no_org'] += 1
            continue

        org = student.organization

        # Générer le card_number
        # Lock last card for this org & holder type
        last_card = (
            CardAccount.objects
            .select_for_update()
            .filter(organization=org, holder_type=holder_type)
            .order_by("-created_at")
            .first()
        )

        if last_card and last_card.card_number:
            prefix_len = len(org.card_prefix + type_code)
            try:
                # strip prefix and leading zeros, get integer
                serial = int(last_card.card_number[prefix_len:]) + 1
            except ValueError:
                serial = 1
        else:
            serial = 1

        # Construct new card_number
        card_number = f"{org.card_prefix}{type_code}{serial:05d}"

        # Vérifier que le card_number n'existe pas déjà
        if CardAccount.objects.filter(card_number=card_number).exists():
            print(f"   ⚠️  Carte {card_number} existe déjà, incrémentation...")
            # Trouver le prochain numéro disponible
            while CardAccount.objects.filter(card_number=card_number).exists():
                serial += 1
                card_number = f"{org.card_prefix}EL{serial:05d}"

        # Créer la carte
        card_data = {
            'card_number': card_number,
            'holder_type': 'student',
            'holder_first_name': student.first_name or '',
            'holder_last_name': student.last_name or '',
            'holder_phone_number': student.phone_number or None,
            'organization': org,
            'user': student.user if student.user else None,
            'balance': 0,
            'status': 'active',
            'is_active': True,
        }

        print(f"   {'[DRY RUN] ' if DRY_RUN else ''}✅ Création: {student.last_name} {student.first_name} → {card_number}")

        if not DRY_RUN:
            with transaction.atomic():
                # Créer la carte
                card = CardAccount.objects.create(**card_data)

                # Lier la carte à l'étudiant
                student.card_account = card
                student.save(update_fields=['card_account'])

                stats['cards_created'] += 1

    except Exception as e:
        error_msg = f"{student.last_name} {student.first_name}: {str(e)}"
        print(f"   ❌ Erreur: {error_msg}")
        stats['errors'] += 1
        stats['errors_list'].append(error_msg)

# 3. Résumé
print("\n" + "=" * 80)
print("RÉSUMÉ")
print("=" * 80)

print(f"""
Statistiques:
   Étudiants sans carte (départ): {stats['students_no_card']}
   Étudiants sans organisation: {stats['students_no_org']}

   Cartes créées: {stats['cards_created']}
   Erreurs: {stats['errors']}
""")

if stats['errors'] > 0:
    print("Détails des erreurs:")
    for error in stats['errors_list'][:10]:  # Limiter à 10 premières erreurs
        print(f"   - {error}")

# Vérification finale
if not DRY_RUN:
    students_still_no_card = StudentProfile.objects.filter(card_account__isnull=True).count()
    print(f"\nÉtudiants sans carte (restants): {students_still_no_card}")
    print("\n✅ Cartes créées et liées!")
else:
    print("\n⚠️  RAPPEL: Mode DRY RUN - Aucune carte créée")
    print("   Pour créer les cartes: éditer le script et mettre DRY_RUN = False")

print("\n" + "=" * 80)
print("FIN")
print("=" * 80)
