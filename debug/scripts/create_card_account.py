#!/usr/bin/env python
"""Script pour créer un compte de carte pour tester FedaPay"""
import os
import django

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'cafette.settings')
django.setup()

from django.db import transaction
from accounts.models import CustomUser, UserOrganizationRole
from organizations.models import Organization, ParentProfile, StudentProfile, Family
from cards.models import CardAccount

# Désactiver le signal QR
from django.db.models.signals import post_save
from cards.signals import generate_or_update_card_pdf
post_save.disconnect(generate_or_update_card_pdf, sender=CardAccount)

print("=" * 70)
print(" Création d'un compte de carte pour test FedaPay")
print("=" * 70)
print()

try:
    org = Organization.objects.first()
    if not org:
        print("❌ Aucune organisation trouvée")
        exit(1)

    print(f"✓ Organisation: {org.name}")

    # Créer ou récupérer l'utilisateur parent
    parent_user, created = CustomUser.objects.get_or_create(
        username="test_parent",
        defaults={
            "email": "parent@test.com",
            "first_name": "Jean",
            "last_name": "Dupont",
            "is_active": True,
        }
    )
    if created:
        parent_user.set_password("password123")
        parent_user.save()
        print(f"✓ Utilisateur parent créé: {parent_user.username}")
    else:
        print(f"• Utilisateur parent existe: {parent_user.username}")

    # Créer le profil parent (sans current_organization)
    parent_profile = None
    try:
        parent_profile = ParentProfile.objects.get(user=parent_user)
        print(f"• Profil parent existe")
    except ParentProfile.DoesNotExist:
        parent_profile = ParentProfile.objects.create(
            user=parent_user,
            first_name="Jean",
            last_name="Dupont",
            phone_number="+22892177441",
            organization=org,
        )
        print(f"✓ Profil parent créé")

    # Rôle parent
    role, created = UserOrganizationRole.objects.get_or_create(
        user=parent_user,
        organization=org,
        defaults={"role": UserOrganizationRole.Role.PARENT}
    )
    print(f"{'✓' if created else '•'} Rôle PARENT")

    # Créer l'étudiant
    student_user, created = CustomUser.objects.get_or_create(
        username="test_student",
        defaults={
            "email": "student@test.com",
            "first_name": "Marie",
            "last_name": "Dupont",
            "is_active": True,
        }
    )
    if created:
        student_user.set_password("password123")
        student_user.save()
        print(f"✓ Utilisateur étudiant créé: {student_user.username}")
    else:
        print(f"• Utilisateur étudiant existe: {student_user.username}")

    # Profil étudiant
    student_profile = None
    try:
        student_profile = StudentProfile.objects.get(user=student_user)
        print(f"• Profil étudiant existe")
    except StudentProfile.DoesNotExist:
        student_profile = StudentProfile.objects.create(
            user=student_user,
            first_name="Marie",
            last_name="Dupont",
            date_of_birth="2010-05-15",
            gender="F",
            organization=org,
        )
        print(f"✓ Profil étudiant créé")

    # Famille
    family, created = Family.objects.get_or_create(
        name="Famille Dupont",
        defaults={"organization": org}
    )
    if parent_profile not in family.parents.all():
        family.parents.add(parent_profile)
    if student_profile not in family.students.all():
        family.students.add(student_profile)
    print(f"{'✓' if created else '•'} Famille créée/liée")

    # Compte de carte
    if hasattr(student_profile, 'card_account') and student_profile.card_account:
        card_account = student_profile.card_account
        print(f"• Compte carte existe: {card_account.card_number} (Solde: {card_account.balance} FCFA)")
    else:
        card_account = CardAccount.objects.create(
            card_number=f"{org.card_prefix}001",
            holder_first_name="Marie",
            holder_last_name="Dupont",
            holder_phone_number="+22892177441",
            holder_type="student",
            balance=0,
            organization=org,
            is_active=True,
            user=student_user,
        )
        student_profile.card_account = card_account
        student_profile.save(update_fields=['card_account'])
        print(f"✓ Compte carte créé: {card_account.card_number}")

    print()
    print("=" * 70)
    print(" ✓ Configuration terminée !")
    print("=" * 70)
    print()
    print(f"Login: test_parent / password123")
    print(f"Carte: {card_account.card_number}")
    print(f"Solde: {card_account.balance} FCFA")
    print()

finally:
    # Réactiver le signal
    post_save.connect(generate_or_update_card_pdf, sender=CardAccount)
