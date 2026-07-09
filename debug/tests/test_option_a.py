#!/usr/bin/env python
"""
Test de l'Option A: Bypass TenantManager via la table M2M through
Usage: python manage.py shell < test_option_a.py
"""

print("=" * 80)
print("TEST OPTION A: Bypass TenantManager")
print("=" * 80)

from organizations.models import ParentProfile, ParentAccountCredential, Family, StudentProfile
from cafette.context import set_current_organization, get_current_organization
from django.db import connection

# 1. Prendre un credential avec parent
cred = ParentAccountCredential.objects.first()

if not cred or not cred.parent:
    print("\n❌ Aucun credential avec parent trouvé")
    exit()

parent = cred.parent
print(f"\n👤 Parent: {parent.full_name}")
print(f"   ID: {parent.id}")
print(f"   Organization: {parent.organization}")

# 2. Test SANS contexte d'organisation (pour montrer le problème)
print("\n" + "=" * 80)
print("TEST 1: Méthode Standard (AVEC TenantManager)")
print("=" * 80)

# Réinitialiser le contexte
set_current_organization(None)
current_org = get_current_organization()
print(f"\nContexte actuel: {current_org}")

# Accès standard via TenantManager
families_standard = parent.families.all()
print(f"\n❌ parent.families.all() (TenantManager): {families_standard.count()} familles")

# Vérifier via SQL combien il devrait y avoir
with connection.cursor() as cursor:
    cursor.execute("""
        SELECT COUNT(*)
        FROM organizations_family_parents
        WHERE parentprofile_id = %s
    """, [parent.id])
    family_count_sql = cursor.fetchone()[0]

print(f"✅ SQL direct (M2M table): {family_count_sql} familles")

# 3. Test AVEC l'Option A (bypass TenantManager)
print("\n" + "=" * 80)
print("TEST 2: Option A (Bypass TenantManager)")
print("=" * 80)

# ✅ OPTION A: Accès direct aux IDs via la table through
family_ids = list(parent.families.through.objects.filter(
    parentprofile_id=parent.id
).values_list('family_id', flat=True))

print(f"\n✅ Family IDs via through table: {family_ids}")
print(f"   Nombre: {len(family_ids)}")

# Récupérer les familles avec ces IDs (bypass TenantManager)
if family_ids:
    families_bypass = Family.objects.filter(id__in=family_ids)
    print(f"✅ Familles récupérées: {families_bypass.count()}")

    # Détails des familles
    print(f"\n📋 Détails des familles:")
    for family in families_bypass:
        print(f"\n   Famille: {family.name} (ID: {family.id})")

        # Bypass TenantManager pour les étudiants aussi
        student_ids = list(family.students.through.objects.filter(
            family_id=family.id
        ).values_list('studentprofile_id', flat=True))

        print(f"      Student IDs: {student_ids}")

        if student_ids:
            students = StudentProfile.objects.filter(id__in=student_ids)
            print(f"      Étudiants récupérés: {students.count()}")

            for student in students:
                print(f"         👦 {student.full_name}", end='')

                if hasattr(student, 'card_account') and student.card_account:
                    card = student.card_account
                    print(f" ✅ Carte: {card.formatted_card_number}")
                else:
                    print(f" ⚠️  Pas de carte")
        else:
            print(f"      ⚠️  Aucun student_id trouvé")
else:
    print(f"❌ Aucun family_id trouvé")

# 4. Simuler la génération de children_data avec l'Option A
print("\n" + "=" * 80)
print("TEST 3: Simulation children_data (Option A)")
print("=" * 80)

children_data = []

# Récupérer les family IDs
family_ids = list(parent.families.through.objects.filter(
    parentprofile_id=parent.id
).values_list('family_id', flat=True))

if family_ids:
    families = Family.objects.filter(id__in=family_ids)

    for family in families:
        # Récupérer les student IDs
        student_ids = list(family.students.through.objects.filter(
            family_id=family.id
        ).values_list('studentprofile_id', flat=True))

        if student_ids:
            students = StudentProfile.objects.filter(id__in=student_ids)

            for student in students:
                if hasattr(student, 'card_account') and student.card_account:
                    card = student.card_account
                    children_data.append({
                        'name': student.full_name,
                        'card_number': card.formatted_card_number
                    })

print(f"\n✅ children_data généré: {len(children_data)} enfant(s)")

if children_data:
    print(f"\n📋 Liste des enfants:")
    for child in children_data:
        print(f"   • {child['name']} | {child['card_number']}")
else:
    print(f"\n⚠️  Aucun enfant avec carte trouvé")

# 5. Comparaison
print("\n" + "=" * 80)
print("COMPARAISON")
print("=" * 80)

print(f"""
Méthode Standard (TenantManager):
   parent.families.all(): {families_standard.count()} familles

Option A (Bypass via through table):
   family_ids: {len(family_ids)} IDs
   Family.objects.filter(id__in=...): {families_bypass.count() if family_ids else 0} familles
   children_data: {len(children_data)} enfants

SQL Direct:
   M2M table count: {family_count_sql} familles

✅ Succès si Option A trouve les mêmes données que SQL!
""")

# 6. Test de génération de PDF avec Option A
print("\n" + "=" * 80)
print("TEST 4: Génération PDF avec Option A")
print("=" * 80)

try:
    from organizations.services.credentials_generator import generate_parent_invitation_pdf

    print(f"\n🧪 Génération PDF pour: {parent.full_name}")

    pdf_path = generate_parent_invitation_pdf(
        cred.identifier,
        cred.password,
        parent
    )

    print(f"\n✅ PDF généré: {pdf_path}")

    # Vérifier le fichier
    import os
    if os.path.exists(pdf_path):
        file_size = os.path.getsize(pdf_path)
        print(f"   Taille: {file_size} bytes")

        if file_size > 5000:
            print(f"   ✅ PDF semble valide (> 5KB)")
        else:
            print(f"   ⚠️  PDF petit - vérifier manuellement")
    else:
        print(f"   ❌ Fichier non trouvé")

except Exception as e:
    print(f"\n❌ Erreur: {e}")
    import traceback
    traceback.print_exc()

print("\n" + "=" * 80)
print("FIN DES TESTS - OPTION A")
print("=" * 80)
