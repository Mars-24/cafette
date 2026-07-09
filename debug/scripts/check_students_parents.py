#!/usr/bin/env python
"""
Check if students have parent email lists
"""
import os
import sys
import django

# Setup Django
sys.path.insert(0, os.path.dirname(__file__))
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'cafette.settings')
django.setup()

from organizations.models import StudentProfile, ParentProfile
from django.db.models import Q

def main():
    print("=" * 60)
    print("STUDENTS WITH PARENT EMAILS")
    print("=" * 60)

    # Get organization
    from organizations.models import Organization
    org = Organization.objects.first()
    print(f"\nOrganization: {org.name if org else 'None'}\n")

    if not org:
        print("No organization found!")
        return

    # Get students with parent emails
    students = StudentProfile.objects.filter(
        organization=org,
        parent_email_list__isnull=False
    ).exclude(parent_email_list="")

    print(f"Students with parent emails: {students.count()}\n")

    # Get all parents
    parents = ParentProfile.objects.filter(organization=org)
    print(f"Total parents: {parents.count()}\n")

    # Check matching
    for student in students[:10]:
        print(f"Student: {student.full_name()}")
        print(f"  Classroom: {student.classroom}")
        print(f"  Card: {student.card_account.formatted_card_number if student.card_account else 'N/A'}")
        print(f"  Parent emails: {student.parent_email_list}")

        # Find matching parents
        email_list = [e.strip().lower() for e in student.parent_email_list.split(",") if e.strip()]
        matched = parents.filter(email__in=email_list)
        print(f"  Matched parents: {matched.count()}")
        for p in matched:
            print(f"    - {p.full_name} ({p.email})")
        print()

    print("=" * 60)

if __name__ == "__main__":
    main()
