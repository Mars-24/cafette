#!/usr/bin/env python
"""
Tester qu'il n'y a pas de doublons d'enfants dans les PDFs
Usage: python manage.py shell < test_no_duplicates.py
"""

print("=" * 80)
print("TEST: Vérification des Doublons d'Enfants")
print("=" * 80)

from organizations.models import ParentProfile, ParentAccountCredential
from organizations.services.credentials_generator import generate_parent_invitation_pdf
import os

# Chercher le parent YERIMA-KORIKO Larba spécifiquement
print("\n🔍 Recherche du parent YERIMA-KORIKO Larba...\n")

yerima_parent = ParentProfile.objects.filter(
    last_name__icontains='YERIMA'
).first()

if yerima_parent:
    print(f"✅ Parent trouvé: {yerima_parent.full_name}")
else:
    print("⚠️  Parent YERIMA-KORIKO non trouvé, test avec un autre parent...")
    yerima_parent = ParentProfile.objects.first()

if not yerima_parent:
    print("❌ Aucun parent disponible pour le test")
    exit()

# Vérifier les familles et enfants
print(f"\n📊 Analyse du parent: {yerima_parent.full_name}\n")

families = yerima_parent.families.all()
print(f"Familles: {families.count()}")

all_students = []
for family in families:
    students = family.students.all()
    print(f"\n   Famille: {family.name}")
    print(f"   Étudiants: {students.count()}")

    for student in students:
        all_students.append(student)
        has_card = hasattr(student, 'card_account') and student.card_account
        card_info = f"Carte: {student.card_account.formatted_card_number}" if has_card else "Pas de carte"
        print(f"      - {student.full_name} ({card_info})")

# Vérifier les doublons potentiels
print(f"\n" + "=" * 80)
print("ANALYSE DES DOUBLONS")
print("=" * 80)

from collections import Counter

# Compter les occurrences par ID
student_ids = [s.id for s in all_students]
id_counts = Counter(student_ids)

# Compter les occurrences par nom
student_names = [s.full_name for s in all_students]
name_counts = Counter(student_names)

print(f"\nTotal d'étudiants trouvés: {len(all_students)}")
print(f"Étudiants uniques (par ID): {len(set(student_ids))}")
print(f"Étudiants uniques (par nom): {len(set(student_names))}")

if len(all_students) > len(set(student_ids)):
    print(f"\n⚠️  DOUBLONS DÉTECTÉS (par ID):")
    for student_id, count in id_counts.items():
        if count > 1:
            student = next(s for s in all_students if s.id == student_id)
            print(f"   {student.full_name} (ID: {student_id}): {count} fois")
else:
    print(f"\n✅ Pas de doublons par ID")

if len(all_students) > len(set(student_names)):
    print(f"\n⚠️  DOUBLONS DÉTECTÉS (par nom):")
    for name, count in name_counts.items():
        if count > 1:
            print(f"   {name}: {count} fois")
else:
    print(f"\n✅ Pas de doublons par nom")

# Générer le PDF
print(f"\n" + "=" * 80)
print("GÉNÉRATION DU PDF")
print("=" * 80)

cred = ParentAccountCredential.objects.filter(parent=yerima_parent).first()

if not cred:
    print(f"\n❌ Pas de credential pour {yerima_parent.full_name}")
    exit()

print(f"\nCredential: {cred.identifier}")

try:
    pdf_path = generate_parent_invitation_pdf(
        cred.identifier,
        cred.password,
        yerima_parent
    )

    print(f"\n✅ PDF généré: {pdf_path}")

    # Vérifier le fichier
    if os.path.exists(pdf_path):
        file_size = os.path.getsize(pdf_path)
        print(f"   Taille: {file_size:,} bytes ({file_size/1024:.1f} KB)")
        print(f"\n📄 Pour vérifier visuellement:")
        print(f"   {pdf_path}")
    else:
        print(f"   ❌ Fichier PDF non trouvé!")

except Exception as e:
    print(f"\n❌ Erreur: {e}")
    import traceback
    traceback.print_exc()

# Vérification dans les logs
print(f"\n" + "=" * 80)
print("VÉRIFICATION DANS LES LOGS")
print("=" * 80)

print(f"""
Vérifier dans les logs de génération:

1. Chercher: "Found X unique children with cards"
   → Le nombre doit correspondre aux enfants uniques, pas au total

2. Chercher: "Skipping duplicate:"
   → Si présent, confirme qu'un doublon a été évité

3. Vérifier visuellement le PDF:
   → Ouvrir {pdf_path if 'pdf_path' in locals() else 'le PDF'}
   → Compter les enfants affichés
   → Comparer avec le nombre unique attendu: {len(set(student_ids))}
""")

print("\n" + "=" * 80)
print("FIN DU TEST")
print("=" * 80)
