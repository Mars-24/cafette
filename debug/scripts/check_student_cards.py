#!/usr/bin/env python
"""
Vérifier l'association entre StudentProfile et CardAccount
Usage: python manage.py shell < check_student_cards.py
"""

print("=" * 80)
print("DIAGNOSTIC: StudentProfile ↔ CardAccount")
print("=" * 80)

from organizations.models import StudentProfile
from cards.models import CardAccount
from django.db import connection

# 1. Compter les étudiants et cartes
print("\n📊 COMPTAGE GLOBAL\n")

with connection.cursor() as cursor:
    cursor.execute("SELECT COUNT(*) FROM organizations_studentprofile")
    students_count = cursor.fetchone()[0]

    cursor.execute("SELECT COUNT(*) FROM cards_cardaccount")
    cards_count = cursor.fetchone()[0]

    cursor.execute("SELECT COUNT(*) FROM cards_cardaccount WHERE holder_type = 'student'")
    student_cards_count = cursor.fetchone()[0]

print(f"StudentProfile (SQL): {students_count}")
print(f"CardAccount total (SQL): {cards_count}")
print(f"CardAccount holder_type='student' (SQL): {student_cards_count}")

# 2. Vérifier les étudiants avec/sans carte
print("\n" + "=" * 80)
print("ÉTUDIANTS AVEC/SANS CARTE")
print("=" * 80)

with connection.cursor() as cursor:
    # Étudiants avec card_account_id
    cursor.execute("""
        SELECT COUNT(*)
        FROM organizations_studentprofile
        WHERE card_account_id IS NOT NULL
    """)
    students_with_card = cursor.fetchone()[0]

    # Étudiants sans card_account_id
    cursor.execute("""
        SELECT COUNT(*)
        FROM organizations_studentprofile
        WHERE card_account_id IS NULL
    """)
    students_without_card = cursor.fetchone()[0]

print(f"\n✅ Étudiants avec card_account_id: {students_with_card}")
print(f"❌ Étudiants sans card_account_id: {students_without_card}")

# 3. Vérifier les cartes avec/sans étudiant
print("\n" + "=" * 80)
print("CARTES AVEC/SANS ÉTUDIANT")
print("=" * 80)

with connection.cursor() as cursor:
    # Cartes de type student avec student lié
    cursor.execute("""
        SELECT COUNT(*)
        FROM cards_cardaccount c
        WHERE c.holder_type = 'student'
        AND EXISTS (
            SELECT 1 FROM organizations_studentprofile s
            WHERE s.card_account_id = c.id
        )
    """)
    cards_with_student = cursor.fetchone()[0]

    # Cartes de type student sans student lié
    cursor.execute("""
        SELECT COUNT(*)
        FROM cards_cardaccount c
        WHERE c.holder_type = 'student'
        AND NOT EXISTS (
            SELECT 1 FROM organizations_studentprofile s
            WHERE s.card_account_id = c.id
        )
    """)
    cards_without_student = cursor.fetchone()[0]

print(f"\n✅ Cartes (holder_type=student) avec StudentProfile lié: {cards_with_student}")
print(f"❌ Cartes (holder_type=student) sans StudentProfile lié: {cards_without_student}")

# 4. Échantillon d'étudiants sans carte
print("\n" + "=" * 80)
print("ÉCHANTILLON: Étudiants SANS carte (10 premiers)")
print("=" * 80)

with connection.cursor() as cursor:
    cursor.execute("""
        SELECT id, first_name, last_name, email, student_id
        FROM organizations_studentprofile
        WHERE card_account_id IS NULL
        ORDER BY created_at DESC
        LIMIT 10
    """)

    students = cursor.fetchall()

    if students:
        print(f"\n{len(students)} étudiant(s) trouvé(s):\n")
        for student_id, first_name, last_name, email, student_id_str in students:
            print(f"   ID: {student_id}")
            print(f"   Nom: {last_name} {first_name}")
            print(f"   Email: {email or 'N/A'}")
            print(f"   Student ID: {student_id_str or 'N/A'}")
            print()
    else:
        print("\n✅ Tous les étudiants ont une carte!")

# 5. Échantillon de cartes sans étudiant
print("=" * 80)
print("ÉCHANTILLON: Cartes SANS étudiant (10 premières)")
print("=" * 80)

with connection.cursor() as cursor:
    cursor.execute("""
        SELECT c.id, c.card_number, c.holder_first_name, c.holder_last_name, c.holder_type
        FROM cards_cardaccount c
        WHERE c.holder_type = 'student'
        AND NOT EXISTS (
            SELECT 1 FROM organizations_studentprofile s
            WHERE s.card_account_id = c.id
        )
        ORDER BY c.created_at DESC
        LIMIT 10
    """)

    cards = cursor.fetchall()

    if cards:
        print(f"\n{len(cards)} carte(s) trouvée(s):\n")
        for card_id, card_number, first_name, last_name, holder_type in cards:
            print(f"   ID: {card_id}")
            print(f"   Numéro: {card_number}")
            print(f"   Nom: {last_name} {first_name}")
            print(f"   Type: {holder_type}")
            print()
    else:
        print("\n✅ Toutes les cartes student ont un StudentProfile lié!")

# 6. Stratégie de liaison
print("=" * 80)
print("STRATÉGIE DE LIAISON")
print("=" * 80)

print(f"""
Scénarios possibles:

1. Cartes existent, étudiants existent, mais pas liés
   → Lier via matching (nom, email, student_id)

2. Étudiants existent, cartes n'existent pas
   → Créer des CardAccount pour ces étudiants

3. Cartes existent, étudiants n'existent pas
   → Créer des StudentProfile pour ces cartes

Statistiques actuelles:
   - Étudiants sans carte: {students_without_card}
   - Cartes sans étudiant: {cards_without_student}

Actions recommandées:
""")

if students_without_card > 0 and cards_without_student > 0:
    print("   1. Essayer de lier les cartes existantes aux étudiants (matching)")
    print("   2. Créer de nouvelles cartes pour les étudiants restants")
elif students_without_card > 0:
    print("   1. Créer des CardAccount pour les étudiants sans carte")
elif cards_without_student > 0:
    print("   1. Lier les cartes orphelines aux étudiants existants")
else:
    print("   ✅ Tous les étudiants ont une carte!")

print("\n" + "=" * 80)
print("FIN DU DIAGNOSTIC")
print("=" * 80)
