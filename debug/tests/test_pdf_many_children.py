#!/usr/bin/env python
"""
Tester la génération de PDF pour les parents avec beaucoup d'enfants
Usage: python manage.py shell < test_pdf_many_children.py
"""

print("=" * 80)
print("TEST: Génération PDF avec Beaucoup d'Enfants")
print("=" * 80)

from organizations.models import ParentProfile, ParentAccountCredential
from organizations.services.credentials_generator import generate_parent_invitation_pdf
import os

# Trouver le parent avec le plus d'enfants
print("\n📊 Recherche du parent avec le plus d'enfants...\n")

parents_with_children = []

for parent in ParentProfile.objects.all()[:50]:  # Limiter pour performance
    children_count = 0
    for family in parent.families.all():
        children_count += family.students.filter(card_account__isnull=False).count()

    if children_count > 0:
        parents_with_children.append({
            'parent': parent,
            'count': children_count
        })

# Trier par nombre d'enfants décroissant
parents_with_children.sort(key=lambda x: x['count'], reverse=True)

print(f"Top 10 parents avec le plus d'enfants:\n")
for idx, item in enumerate(parents_with_children[:10], 1):
    parent = item['parent']
    count = item['count']
    print(f"   {idx}. {parent.full_name}: {count} enfant(s) avec carte")

if not parents_with_children:
    print("\n❌ Aucun parent avec enfants trouvé!")
    exit()

# Prendre le parent avec le plus d'enfants
test_parent = parents_with_children[0]['parent']
test_count = parents_with_children[0]['count']

print(f"\n" + "=" * 80)
print(f"TEST avec: {test_parent.full_name} ({test_count} enfants)")
print("=" * 80)

# Récupérer le credential
cred = ParentAccountCredential.objects.filter(parent=test_parent).first()

if not cred:
    print(f"\n❌ Pas de credential pour {test_parent.full_name}")
    exit()

print(f"\nCredential: {cred.identifier}")

# Lister les enfants qui seront dans le PDF
print(f"\n📋 Enfants qui seront affichés:\n")

child_number = 0
for family in test_parent.families.all():
    students = family.students.all()
    for student in students:
        if hasattr(student, 'card_account') and student.card_account:
            child_number += 1
            card = student.card_account
            print(f"   {child_number}. {student.full_name} | {card.formatted_card_number}")

# Générer le PDF
print(f"\n" + "=" * 80)
print(f"GÉNÉRATION DU PDF")
print("=" * 80)

try:
    pdf_path = generate_parent_invitation_pdf(
        cred.identifier,
        cred.password,
        test_parent
    )

    print(f"\n✅ PDF généré: {pdf_path}")

    # Vérifier le fichier
    if os.path.exists(pdf_path):
        file_size = os.path.getsize(pdf_path)
        print(f"   Taille: {file_size:,} bytes ({file_size/1024:.1f} KB)")

        if file_size > 10000:
            print(f"   ✅ PDF semble valide")
            print(f"\n📄 Ouvrir le PDF pour vérifier:")
            print(f"   {pdf_path}")
            print(f"\n   Vérifier que:")
            print(f"   1. Tous les {test_count} enfants sont affichés")
            print(f"   2. Les numéros de carte sont lisibles")
            print(f"   3. Le texte n'est pas trop petit")
            print(f"   4. Les noms complets sont visibles")
        else:
            print(f"   ⚠️  PDF très petit - possible erreur")
    else:
        print(f"   ❌ Fichier PDF non trouvé!")

except Exception as e:
    print(f"\n❌ Erreur: {e}")
    import traceback
    traceback.print_exc()

# Test avec d'autres parents
print(f"\n" + "=" * 80)
print(f"TEST RAPIDE: 3 autres parents")
print("=" * 80)

for item in parents_with_children[1:4]:
    parent = item['parent']
    count = item['count']

    cred = ParentAccountCredential.objects.filter(parent=parent).first()
    if not cred:
        continue

    try:
        print(f"\n   {parent.full_name} ({count} enfants)...", end=' ')
        pdf_path = generate_parent_invitation_pdf(cred.identifier, cred.password, parent)
        if os.path.exists(pdf_path):
            size = os.path.getsize(pdf_path)
            print(f"✅ {size/1024:.1f} KB")
        else:
            print(f"❌ Fichier non créé")
    except Exception as e:
        print(f"❌ Erreur: {e}")

print("\n" + "=" * 80)
print("FIN DES TESTS")
print("=" * 80)

print(f"""
📝 VÉRIFICATION MANUELLE REQUISE:

1. Ouvrir le PDF principal:
   {pdf_path if 'pdf_path' in locals() else 'N/A'}

2. Vérifier visuellement:
   ✓ Tous les enfants sont affichés
   ✓ Les numéros de carte sont lisibles
   ✓ Le texte a une taille raisonnable (pas trop petit)
   ✓ Les noms ne sont pas coupés
   ✓ La mise en page est propre

3. Si le texte est trop petit:
   → Éditer credentials_generator.py
   → Augmenter fontSize dans small_style (ligne 139)
   → Augmenter leading pour plus d'espace (ligne 140)
""")
