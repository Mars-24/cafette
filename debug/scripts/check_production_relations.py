#!/usr/bin/env python
"""
Vérifier les relations dans la base de production
Usage: python manage.py shell < check_production_relations.py
"""

print("=" * 80)
print("VÉRIFICATION BASE DE PRODUCTION")
print("=" * 80)

from organizations.models import ParentProfile, StudentProfile, Family, ParentAccountCredential
from cards.models import CardAccount
from django.db.models import Count

# 1. Compter les données
print("\n📊 COMPTAGE GLOBAL\n")
print(f"Credentials: {ParentAccountCredential.objects.count()}")
print(f"Parents (ParentProfile): {ParentProfile.objects.count()}")
print(f"Familles: {Family.objects.count()}")
print(f"Étudiants: {StudentProfile.objects.count()}")
print(f"Cartes: {CardAccount.objects.count()}")

# 2. Vérifier les credentials avec parents
print("\n" + "=" * 80)
print("CREDENTIALS → PARENTS")
print("=" * 80)

creds_with_parent = ParentAccountCredential.objects.exclude(parent__isnull=True).count()
creds_without_parent = ParentAccountCredential.objects.filter(parent__isnull=True).count()

print(f"\n✅ Credentials avec parent: {creds_with_parent}")
print(f"❌ Credentials sans parent: {creds_without_parent}")

# 3. Vérifier les parents avec familles
if ParentProfile.objects.exists():
    print("\n" + "=" * 80)
    print("PARENTS → FAMILLES")
    print("=" * 80)

    parents_with_families = ParentProfile.objects.annotate(
        family_count=Count('families')
    ).filter(family_count__gt=0).count()

    parents_without_families = ParentProfile.objects.annotate(
        family_count=Count('families')
    ).filter(family_count=0).count()

    print(f"\n✅ Parents avec famille(s): {parents_with_families}")
    print(f"❌ Parents sans famille: {parents_without_families}")

    # Échantillon de parents
    print(f"\n📋 Échantillon de 5 parents:")
    for parent in ParentProfile.objects.all()[:5]:
        families = parent.families.count()
        print(f"   {parent.full_name} → {families} famille(s)")

# 4. Vérifier les familles avec étudiants
if Family.objects.exists():
    print("\n" + "=" * 80)
    print("FAMILLES → ÉTUDIANTS")
    print("=" * 80)

    families_with_students = Family.objects.annotate(
        student_count=Count('students')
    ).filter(student_count__gt=0).count()

    families_without_students = Family.objects.annotate(
        student_count=Count('students')
    ).filter(student_count=0).count()

    print(f"\n✅ Familles avec étudiant(s): {families_with_students}")
    print(f"❌ Familles sans étudiant: {families_without_students}")

# 5. Vérifier les étudiants avec cartes
if StudentProfile.objects.exists():
    print("\n" + "=" * 80)
    print("ÉTUDIANTS → CARTES")
    print("=" * 80)

    students_with_card = 0
    students_without_card = 0

    for student in StudentProfile.objects.all():
        if hasattr(student, 'card_account') and student.card_account:
            students_with_card += 1
        else:
            students_without_card += 1

    print(f"\n✅ Étudiants avec carte: {students_with_card}")
    print(f"❌ Étudiants sans carte: {students_without_card}")

# 6. Test spécifique pour AWONA Guy Martial
print("\n" + "=" * 80)
print("TEST SPÉCIFIQUE: AWONA Guy Martial")
print("=" * 80)

awona_cred = ParentAccountCredential.objects.filter(identifier='CLRPA00350').first()

if awona_cred:
    print(f"\n✅ Credential trouvé: {awona_cred.identifier}")
    print(f"   Parent lié: {awona_cred.parent}")

    if awona_cred.parent:
        parent = awona_cred.parent
        print(f"   Nom complet: {parent.full_name}")
        print(f"   Email: {parent.email}")

        families = parent.families.all()
        print(f"   Familles: {families.count()}")

        if families.count() > 0:
            for family in families:
                print(f"\n   📋 Famille: {family.name}")
                students = family.students.all()
                print(f"      Étudiants: {students.count()}")

                for student in students:
                    print(f"         👦 {student.full_name}")
                    if hasattr(student, 'card_account') and student.card_account:
                        print(f"            Carte: {student.card_account.card_number}")
                    else:
                        print(f"            ⚠️  Pas de carte")
        else:
            print(f"\n   ❌ PROBLÈME: Parent pas dans de famille!")
    else:
        print(f"   ❌ PROBLÈME: Pas de parent lié à ce credential!")
else:
    print(f"\n❌ Credential CLRPA00350 non trouvé!")

# 7. Rechercher les parents par nom
print("\n" + "=" * 80)
print("RECHERCHE PAR NOM: AWONA")
print("=" * 80)

awona_parents = ParentProfile.objects.filter(last_name__icontains='AWONA')
print(f"\n{awona_parents.count()} parent(s) trouvé(s):")

for parent in awona_parents:
    print(f"\n   👤 {parent.full_name}")
    print(f"      Email: {parent.email}")
    print(f"      Familles: {parent.families.count()}")

    # Vérifier si un credential existe
    cred = ParentAccountCredential.objects.filter(parent=parent).first()
    if cred:
        print(f"      Credential: {cred.identifier}")
    else:
        print(f"      ⚠️  Pas de credential")

print("\n" + "=" * 80)
print("DIAGNOSTIC TERMINÉ")
print("=" * 80)

# 8. Résumé et recommandations
print("\n🎯 RÉSUMÉ DU PROBLÈME\n")

if Family.objects.count() == 0:
    print("❌ Aucune famille dans la base de production")
    print("   → Les familles n'ont pas été créées ou importées")

elif StudentProfile.objects.count() == 0:
    print("❌ Aucun étudiant dans la base de production")
    print("   → Les étudiants n'ont pas été créés ou importés")

elif ParentProfile.objects.annotate(fc=Count('families')).filter(fc=0).count() > 0:
    unlinked = ParentProfile.objects.annotate(fc=Count('families')).filter(fc=0).count()
    print(f"❌ {unlinked} parent(s) non lié(s) à des familles")
    print("   → Les relations parent-famille ne sont pas créées")

print("\n💡 SOLUTIONS POSSIBLES\n")
print("1. Importer les familles depuis votre base locale")
print("2. Importer les étudiants depuis votre base locale")
print("3. Créer les relations parent-famille")
print("4. Créer les CardAccount pour les étudiants")
print("5. Synchroniser avec: python manage.py shell < sync_family_cards.py")
