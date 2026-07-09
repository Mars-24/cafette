#!/usr/bin/env python
"""Créer un étudiant avec carte pour un parent existant"""
import os
import django

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'cafette.settings')
django.setup()

from accounts.models import CustomUser, UserOrganizationRole
from organizations.models import Organization, ParentProfile, StudentProfile, Family
from cards.models import CardAccount
from django.db.models.signals import post_save
from cards.signals import generate_or_update_card_pdf
import uuid

# Désactiver signal QR
post_save.disconnect(generate_or_update_card_pdf, sender=CardAccount)

try:
    org = Organization.objects.first()

    # Prendre le premier parent
    parent_role = UserOrganizationRole.objects.filter(
        role=UserOrganizationRole.Role.PARENT
    ).first()

    if not parent_role:
        print("❌ Aucun parent trouvé")
        exit(1)

    parent_user = parent_role.user
    parent_profile = parent_user.parent_profile

    print(f"Parent: {parent_profile.first_name} {parent_profile.last_name}")
    print(f"Username: {parent_user.username}")

    # Créer un utilisateur étudiant
    student_user = CustomUser(
        username=f"student_{parent_user.username}",
        email=f"student_{parent_user.username}@test.com",
        first_name="TestEnfant",
        last_name=parent_profile.last_name,
        is_active=True
    )
    student_user.set_password("password123")
    student_user.save()
    print(f"✓ Étudiant créé: {student_user.username}")

    # Créer profil étudiant
    student_profile = StudentProfile.objects.create(
        user=student_user,
        first_name="TestEnfant",
        last_name=parent_profile.last_name,
        date_of_birth="2010-01-01",
        gender="M",
        organization=org,
    )
    print(f"✓ Profil étudiant créé")

    # Créer/lier famille
    family, created = Family.objects.get_or_create(
        name=f"Famille {parent_profile.last_name}",
        defaults={"organization": org}
    )
    if parent_profile not in family.parents.all():
        family.parents.add(parent_profile)
    family.students.add(student_profile)
    print(f"✓ Famille liée")

    # Créer carte
    card_number = f"{org.card_prefix}{org.next_card_recharge_number:03d}"
    card_account = CardAccount.objects.create(
        card_number=card_number,
        holder_first_name=student_profile.first_name,
        holder_last_name=student_profile.last_name,
        holder_phone_number=parent_profile.phone_number or "+22800000000",
        holder_type="student",
        balance=0,
        organization=org,
        is_active=True,
        user=student_user,
        qr_hash=str(uuid.uuid4())[:12],  # Générer un hash unique
    )
    student_profile.card_account = card_account
    student_profile.save(update_fields=['card_account'])

    print(f"✓ Carte créée: {card_account.card_number}")
    print()
    print("=" * 70)
    print(" ✓ Succès !")
    print("=" * 70)
    print()
    print(f"Parent login: {parent_user.username}")
    print(f"Enfant: {student_profile.first_name} {student_profile.last_name}")
    print(f"Carte: {card_account.card_number} (Solde: {card_account.balance} FCFA)")
    print()
    print("IMPORTANT: Notez le username du parent pour vous connecter!")
    print()

finally:
    post_save.connect(generate_or_update_card_pdf, sender=CardAccount)
