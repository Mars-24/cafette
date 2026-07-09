#!/usr/bin/env python
"""
Test script to verify parent-children relationships
"""
import os
import sys
import django

# Setup Django
sys.path.insert(0, os.path.dirname(__file__))
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'cafette.settings')
django.setup()

from organizations.models import ParentProfile, Family, StudentProfile

def main():
    print("=" * 60)
    print("PARENT-CHILDREN RELATIONSHIP TEST")
    print("=" * 60)

    # Get all parents
    parents = ParentProfile.objects.all()
    print(f"\nTotal parents: {parents.count()}")

    for parent in parents[:5]:  # Test first 5
        print(f"\n{'='*60}")
        print(f"Parent: {parent.full_name}")
        print(f"Email: {parent.email}")

        # Method 1: Via card_accounts (old method)
        cards_via_direct = parent.card_accounts.all()
        print(f"\nVia card_accounts (direct): {cards_via_direct.count()} cards")
        for card in cards_via_direct:
            student = getattr(card, 'student', None)
            if student:
                print(f"  - {student.full_name()} | {card.formatted_card_number}")

        # Method 2: Via families (correct method)
        families = parent.families.all()
        print(f"\nVia families: {families.count()} families")

        children_via_families = []
        for family in families:
            print(f"  Family: {family.name}")
            students = family.students.all()
            print(f"    Students in family: {students.count()}")
            for student in students:
                print(f"      - {student.full_name()}")
                if hasattr(student, 'card_account') and student.card_account:
                    card = student.card_account
                    print(f"        Card: {card.formatted_card_number}")
                    children_via_families.append({
                        'name': student.full_name(),
                        'card': card.formatted_card_number
                    })
                else:
                    print(f"        No card account")

        print(f"\nTotal children via families: {len(children_via_families)}")

    print("\n" + "=" * 60)

if __name__ == "__main__":
    main()
