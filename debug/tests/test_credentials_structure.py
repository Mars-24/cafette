#!/usr/bin/env python
"""
Test script to verify credential structure
"""
import os
import sys
import django

# Setup Django
sys.path.insert(0, os.path.dirname(__file__))
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'cafette.settings')
django.setup()

from organizations.models import ParentAccountCredential, ParentProfile, Family

def main():
    print("=" * 60)
    print("CREDENTIAL STRUCTURE TEST")
    print("=" * 60)

    # Get all credentials
    credentials = ParentAccountCredential.objects.all()[:5]
    print(f"\nTotal credentials: {ParentAccountCredential.objects.count()}")

    for cred in credentials:
        print(f"\n{'='*60}")
        print(f"Identifier: {cred.identifier}")
        print(f"Password: {cred.password}")

        parent = cred.parent
        print(f"\nParent Profile:")
        print(f"  Name: {parent.full_name if parent else 'N/A'}")
        print(f"  Email: {parent.email if parent else 'N/A'}")

        if parent:
            # Check families
            families = parent.families.all()
            print(f"\n  Families: {families.count()}")

            for family in families:
                print(f"    - {family.name}")
                students = family.students.all()
                print(f"      Students: {students.count()}")
                for student in students:
                    print(f"        - {student.full_name()}")
                    if hasattr(student, 'card_account') and student.card_account:
                        print(f"          Card: {student.card_account.formatted_card_number}")

            # Check direct card_accounts
            cards = parent.card_accounts.all()
            print(f"\n  Direct card_accounts: {cards.count()}")
            for card in cards:
                print(f"    - {card.formatted_card_number}")

    print("\n" + "=" * 60)

if __name__ == "__main__":
    main()
