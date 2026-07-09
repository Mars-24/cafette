#!/usr/bin/env python
"""
Script batch pour lier automatiquement tous les parents à leurs enfants
Usage: python manage.py shell < batch_link_all_parents.py
"""

import sys
from organizations.models import ParentProfile, Organization
from organizations.utils import link_family_students_to_parent

print("=" * 70)
print("LIAISON AUTOMATIQUE: Parents -> Cartes des enfants")
print("=" * 70)

# Configuration
DRY_RUN = False  # Mettre à True pour simuler sans faire de modifications
ORGANIZATION_NAME = None  # None = toutes les organisations, ou spécifier le nom

print(f"\n⚙️  Configuration:")
print(f"   Mode: {'SIMULATION (DRY RUN)' if DRY_RUN else 'PRODUCTION'}")
print(f"   Organisation: {ORGANIZATION_NAME or 'Toutes'}")

# Récupérer les parents
if ORGANIZATION_NAME:
    try:
        org = Organization.objects.get(name=ORGANIZATION_NAME)
        parents = ParentProfile.objects.filter(organization=org)
        print(f"\n✅ Organisation trouvée: {org.name}")
    except Organization.DoesNotExist:
        print(f"\n❌ Erreur: Organisation '{ORGANIZATION_NAME}' non trouvée")
        sys.exit(1)
else:
    parents = ParentProfile.objects.all()

parent_count = parents.count()
print(f"\n📊 {parent_count} parent(s) trouvé(s)")

if parent_count == 0:
    print("\n⚠️  Aucun parent à traiter. Script terminé.")
    sys.exit(0)

# Confirmation
if not DRY_RUN:
    print("\n" + "!" * 70)
    print("⚠️  MODE PRODUCTION - Les modifications seront appliquées!")
    print("!" * 70)
    print("\nAppuyez sur Ctrl+C pour annuler, ou attendez 5 secondes...")
    import time
    for i in range(5, 0, -1):
        print(f"   {i}...", end='\r')
        time.sleep(1)
    print("\n✅ Démarrage du traitement...")

# Statistiques globales
global_stats = {
    'parents_processed': 0,
    'parents_with_families': 0,
    'total_success': 0,
    'total_already_linked': 0,
    'total_no_card': 0,
    'total_errors': 0,
}

print("\n" + "=" * 70)

# Traiter chaque parent
for idx, parent in enumerate(parents, 1):
    print(f"\n[{idx}/{parent_count}] 👤 {parent.full_name} ({parent.email})")

    # Vérifier si le parent a des familles
    families_count = parent.families.count()

    if families_count == 0:
        print(f"   ⚠️  Aucune famille associée - ignoré")
        global_stats['parents_processed'] += 1
        continue

    print(f"   📋 {families_count} famille(s)")

    if DRY_RUN:
        print(f"   🔍 SIMULATION - Aucune modification")
        # Compter les étudiants
        students_count = 0
        for family in parent.families.all():
            students_count += family.students.count()
        print(f"   👨‍👩‍👧‍👦 {students_count} étudiant(s) dans les familles")
        global_stats['parents_with_families'] += 1
        global_stats['parents_processed'] += 1
        continue

    # Lier les cartes
    result = link_family_students_to_parent(parent, verbose=False)

    # Mettre à jour les statistiques
    global_stats['parents_processed'] += 1
    global_stats['parents_with_families'] += 1
    global_stats['total_success'] += len(result['success'])
    global_stats['total_already_linked'] += len(result['already_linked'])
    global_stats['total_no_card'] += len(result['no_card'])
    global_stats['total_errors'] += len(result['errors'])

    # Afficher le résumé pour ce parent
    if result['success']:
        print(f"   ✅ {len(result['success'])} carte(s) liée(s)")
        for student_name in result['success']:
            print(f"      • {student_name}")

    if result['already_linked']:
        print(f"   ℹ️  {len(result['already_linked'])} déjà liée(s)")

    if result['no_card']:
        print(f"   ⚠️  {len(result['no_card'])} sans carte")
        for student_name in result['no_card']:
            print(f"      • {student_name}")

    if result['errors']:
        print(f"   ❌ {len(result['errors'])} erreur(s)")
        for error in result['errors']:
            print(f"      • {error}")

# Résumé final
print("\n" + "=" * 70)
print("📊 RÉSUMÉ FINAL")
print("=" * 70)
print(f"\n👥 Parents:")
print(f"   Total traités: {global_stats['parents_processed']}")
print(f"   Avec familles: {global_stats['parents_with_families']}")

if not DRY_RUN:
    print(f"\n📇 Cartes:")
    print(f"   ✅ Nouvellement liées: {global_stats['total_success']}")
    print(f"   ℹ️  Déjà liées: {global_stats['total_already_linked']}")
    print(f"   ⚠️  Sans carte: {global_stats['total_no_card']}")
    print(f"   ❌ Erreurs: {global_stats['total_errors']}")

    total_linked = global_stats['total_success'] + global_stats['total_already_linked']
    print(f"\n🎯 Total de cartes liées: {total_linked}")
else:
    print(f"\n🔍 MODE SIMULATION - Aucune modification effectuée")

print("\n" + "=" * 70)

if not DRY_RUN and global_stats['total_success'] > 0:
    print("\n✅ SUCCÈS - Les liaisons ont été créées")
elif DRY_RUN:
    print("\n💡 Pour exécuter en mode production:")
    print("   1. Ouvrir ce fichier")
    print("   2. Changer DRY_RUN = False")
    print("   3. Re-exécuter: python manage.py shell < batch_link_all_parents.py")

print("\n" + "=" * 70)
print("TRAITEMENT TERMINÉ")
print("=" * 70 + "\n")
