#!/usr/bin/env python
"""
Test que la correction du contexte TenantManager fonctionne
Usage: python manage.py shell < test_tenant_fix.py
"""

print("=" * 80)
print("TEST: Correction TenantManager + full_name")
print("=" * 80)

from organizations.models import ParentProfile, ParentAccountCredential, Family, StudentProfile
from cafette.context import set_current_organization, get_current_organization
from django.db import connection

# 1. État initial - Vérifier le contexte actuel
print("\n📊 ÉTAT INITIAL\n")

current_org = get_current_organization()
print(f"Contexte organisation actuel: {current_org}")

# Compter via SQL vs ORM
with connection.cursor() as cursor:
    cursor.execute("SELECT COUNT(*) FROM organizations_parentprofile")
    parent_count_sql = cursor.fetchone()[0]

parent_count_orm = ParentProfile.objects.count()

print(f"\nParentProfile:")
print(f"  SQL: {parent_count_sql}")
print(f"  ORM: {parent_count_orm}")

if parent_count_sql > 0 and parent_count_orm == 0:
    print(f"  ⚠️  TenantManager bloque l'accès - contexte non défini")
elif parent_count_orm > 0:
    print(f"  ✅ TenantManager fonctionne - contexte défini")

# 2. Test sans définir le contexte
print("\n" + "=" * 80)
print("TEST 1: Sans Contexte d'Organisation")
print("=" * 80)

# Réinitialiser le contexte
set_current_organization(None)

cred = ParentAccountCredential.objects.first()
if cred and cred.parent:
    parent = cred.parent
    print(f"\n👤 Parent: {parent.full_name}")

    families_no_context = parent.families.all()
    print(f"   Familles (sans contexte): {families_no_context.count()}")

    # Vérifier via SQL combien il devrait y avoir
    with connection.cursor() as cursor:
        cursor.execute("""
            SELECT COUNT(*)
            FROM organizations_family_parents
            WHERE parentprofile_id = %s
        """, [parent.id])
        family_count_sql = cursor.fetchone()[0]

    print(f"   Familles (via SQL): {family_count_sql}")

    if family_count_sql > 0 and families_no_context.count() == 0:
        print(f"   ❌ PROBLÈME: TenantManager bloque (attendu avant le fix)")

# 3. Test AVEC contexte défini
print("\n" + "=" * 80)
print("TEST 2: AVEC Contexte d'Organisation (FIX APPLIQUÉ)")
print("=" * 80)

cred = ParentAccountCredential.objects.first()
if cred and cred.parent:
    parent = cred.parent

    # ✅ Définir le contexte explicitement (comme dans le fix)
    if parent.organization:
        set_current_organization(parent.organization)
        print(f"\n✅ Contexte défini: {parent.organization.name}")

    print(f"\n👤 Parent: {parent.full_name}")

    families_with_context = parent.families.all()
    print(f"   Familles (avec contexte): {families_with_context.count()}")

    # Parcourir les familles et enfants
    children_data = []

    for family in families_with_context:
        print(f"\n   📋 Famille: {family.name}")
        students = family.students.all()
        print(f"      Étudiants: {students.count()}")

        for student in students:
            print(f"         👦 {student.full_name}", end='')

            # Test de full_name (sans parenthèses)
            try:
                name = student.full_name  # ✅ Propriété
                name_type = type(name)
                print(f" ({name_type.__name__})", end='')

                if hasattr(student, 'card_account') and student.card_account:
                    card = student.card_account
                    children_data.append({
                        'name': name,
                        'card_number': card.formatted_card_number
                    })
                    print(f" ✅ Carte: {card.formatted_card_number}")
                else:
                    print(f" ⚠️  Pas de carte")

            except Exception as e:
                print(f" ❌ Erreur: {e}")

    print(f"\n   ✅ children_data généré: {len(children_data)} enfant(s)")

    if len(children_data) > 0:
        print(f"\n   📋 Liste des enfants:")
        for child in children_data:
            print(f"      • {child['name']} | {child['card_number']}")
    else:
        print(f"\n   ⚠️  Aucun enfant avec carte trouvé")

# 4. Test de génération de PDF
print("\n" + "=" * 80)
print("TEST 3: Génération de PDF")
print("=" * 80)

cred = ParentAccountCredential.objects.first()
if cred and cred.parent:
    parent = cred.parent

    print(f"\n🧪 Test de génération pour: {parent.full_name}")

    try:
        from organizations.services.credentials_generator import generate_parent_invitation_pdf

        # La fonction devrait maintenant définir le contexte elle-même
        pdf_path = generate_parent_invitation_pdf(
            cred.identifier,
            cred.password,
            parent
        )

        print(f"\n✅ PDF généré avec succès: {pdf_path}")

        # Vérifier que le fichier existe
        import os
        if os.path.exists(pdf_path):
            file_size = os.path.getsize(pdf_path)
            print(f"   Taille: {file_size} bytes")

            if file_size > 1000:  # Au moins 1KB
                print(f"   ✅ PDF semble valide (taille > 1KB)")
            else:
                print(f"   ⚠️  PDF très petit - possible erreur")
        else:
            print(f"   ❌ Fichier PDF non trouvé!")

    except Exception as e:
        print(f"\n❌ Erreur lors de la génération: {e}")
        import traceback
        traceback.print_exc()

# 5. Résumé
print("\n" + "=" * 80)
print("RÉSUMÉ DES TESTS")
print("=" * 80)

print("""
✅ Tests à vérifier:

1. TenantManager bloque SANS contexte (attendu avant fix)
2. TenantManager fonctionne AVEC contexte (fix appliqué)
3. student.full_name fonctionne (propriété sans parenthèses)
4. PDF se génère sans erreur
5. children_data contient les enfants

Si tous les tests passent, le fix est fonctionnel! 🎉
""")

print("=" * 80)
