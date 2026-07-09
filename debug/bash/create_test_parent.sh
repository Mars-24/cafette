#!/bin/bash

# Script to create test parent with child and card account

source venv/bin/activate

python3 << 'EOF'
import os
import django

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'cafette.settings')
django.setup()

from django.db import transaction
from accounts.models import CustomUser, UserOrganizationRole
from organizations.models import Organization, ParentProfile, StudentProfile, Family
from cards.models import CardAccount

# Disable QR generation signal temporarily
from django.db.models.signals import post_save
from cards.signals import generate_or_update_card_pdf
post_save.disconnect(generate_or_update_card_pdf, sender=CardAccount)

print("=" * 70)
print(" Creating test data for FedaPay integration")
print("=" * 70)
print()

try:
    org = Organization.objects.first()
    if not org:
        print("❌ No organization found")
        exit(1)

    print(f"✓ Organization: {org.name}\n")

    with transaction.atomic():
        # 1. Parent User
        print("1. Creating parent user...")
        try:
            parent_user = CustomUser.objects.get(username="test_parent")
            print("   • Already exists")
        except CustomUser.DoesNotExist:
            parent_user = CustomUser(username="test_parent", email="parent@test.com",
                                     first_name="Jean", last_name="Dupont", is_active=True)
            parent_user.set_password("password123")
            parent_user.save()
            print("   ✓ Created")

        # 2. Parent Profile
        print("2. Creating parent profile...")
        parent_profile, created = ParentProfile.objects.get_or_create(
            user=parent_user,
            defaults={"first_name": "Jean", "last_name": "Dupont",
                     "phone_number": "+22892177441", "organization": org}
        )
        print(f"   {'✓ Created' if created else '• Already exists'}")

        # 3. User Role
        print("3. Setting PARENT role...")
        role, created = UserOrganizationRole.objects.get_or_create(
            user=parent_user, organization=org,
            defaults={"role": UserOrganizationRole.Role.PARENT}
        )
        print(f"   {'✓ Set' if created else '• Already set'}")

        # 4. Family
        print("4. Creating family...")
        family, created = Family.objects.get_or_create(
            name="Famille Dupont",
            defaults={"organization": org}
        )
        if parent_profile not in family.parents.all():
            family.parents.add(parent_profile)
        print(f"   ✓ {family.name}")

        # 5. Student User
        print("5. Creating student user...")
        try:
            student_user = CustomUser.objects.get(username="test_student")
            print("   • Already exists")
        except CustomUser.DoesNotExist:
            student_user = CustomUser(username="test_student", email="student@test.com",
                                     first_name="Marie", last_name="Dupont", is_active=True)
            student_user.set_password("password123")
            student_user.save()
            print("   ✓ Created")

        # 6. Student Profile
        print("6. Creating student profile...")
        student_profile, created = StudentProfile.objects.get_or_create(
            user=student_user,
            defaults={"first_name": "Marie", "last_name": "Dupont",
                     "date_of_birth": "2010-05-15", "gender": "F", "organization": org}
        )
        if student_profile not in family.students.all():
            family.students.add(student_profile)
        print(f"   {'✓ Created' if created else '• Already exists'}")

        # 7. Card Account
        print("7. Creating card account...")
        if hasattr(student_profile, 'card_account') and student_profile.card_account:
            card_account = student_profile.card_account
            print(f"   • Already exists: {card_account.card_number}")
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
                user=student_user
            )
            student_profile.card_account = card_account
            student_profile.save(update_fields=['card_account'])
            print(f"   ✓ Created: {card_account.card_number}")

    print()
    print("=" * 70)
    print(" ✓ Setup complete!")
    print("=" * 70)
    print()
    print("Login: test_parent / password123")
    print(f"Card: {card_account.card_number} (Balance: {card_account.balance} FCFA)")
    print()
    print("Next steps:")
    print("  1. Login as test_parent")
    print("  2. Go to card recharge page")
    print("  3. Select Marie Dupont's card")
    print("  4. Test FedaPay payment")
    print()

finally:
    # Re-enable signal
    post_save.connect(generate_or_update_card_pdf, sender=CardAccount)

EOF
