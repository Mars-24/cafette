#!/bin/bash

echo "================================================================="
echo "  Diagnostic - Identifiants parent et recharges"
echo "================================================================="
echo ""

source venv/bin/activate

python manage.py shell << 'EOF'
from accounts.models import CustomUser, UserOrganizationRole
from organizations.models import ParentProfile, StudentProfile
from cards.models import CardAccount, CardRecharge
from django.conf import settings

print(f"Base de données: {settings.DATABASES['default']['NAME']}")
print(f"Environnement: {settings.ENVIRONMENT}")
print()

print("=" * 70)
print(" Parents avec enfants ayant des cartes")
print("=" * 70)

parent_roles = UserOrganizationRole.objects.filter(
    role=UserOrganizationRole.Role.PARENT
)[:10]

found_any = False
for role in parent_roles:
    parent_user = role.user
    try:
        parent_profile = parent_user.parent_profile
        families = parent_profile.families.all()
        for family in families:
            students = family.students.all()
            for student in students:
                if hasattr(student, 'card_account') and student.card_account:
                    if not found_any:
                        found_any = True
                    card = student.card_account
                    print()
                    print(f"✓ Parent: {parent_user.username}")
                    print(f"  Nom: {parent_profile.first_name} {parent_profile.last_name}")
                    print(f"  Enfant: {student.first_name} {student.last_name}")
                    print(f"  Carte: {card.card_number}")
                    print(f"  Solde: {card.balance} FCFA")
    except:
        continue

if not found_any:
    print()
    print("❌ Aucun parent avec enfant ayant une carte trouvé!")

print()
print("=" * 70)
print(" Recharges existantes")
print("=" * 70)
print(f"Total recharges: {CardRecharge.objects.count()}")

if CardRecharge.objects.exists():
    print()
    for r in CardRecharge.objects.order_by('-created_at')[:5]:
        print(f"- Montant: {r.amount} FCFA")
        print(f"  Status: {r.status}")
        print(f"  Référence: {r.reference}")
        print(f"  Carte: {r.card_account.card_number}")
        print(f"  Créé: {r.created_at}")
        print()
else:
    print("  Aucune recharge trouvée")

print()
EOF
