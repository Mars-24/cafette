#!/usr/bin/env python
"""
Script to verify the export setup and diagnose potential issues.
"""
import os
import sys
import django

# Setup Django
sys.path.insert(0, os.path.dirname(__file__))
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'cafette.settings')
django.setup()

from django.conf import settings
from organizations.models import ParentAccountCredential, ParentProfile

def main():
    print("=" * 60)
    print("EXPORT SETUP VERIFICATION")
    print("=" * 60)

    # 1. Check environment
    print(f"\n1. ENVIRONMENT: {settings.ENVIRONMENT if hasattr(settings, 'ENVIRONMENT') else 'Not set'}")
    print(f"   DEBUG: {settings.DEBUG}")

    # 2. Check media paths
    print(f"\n2. MEDIA CONFIGURATION:")
    print(f"   MEDIA_ROOT: {settings.MEDIA_ROOT}")
    print(f"   MEDIA_URL: {settings.MEDIA_URL}")
    print(f"   STATIC_ROOT: {settings.STATIC_ROOT}")

    # 3. Check media folder
    print(f"\n3. MEDIA FOLDER CHECK:")
    if os.path.exists(settings.MEDIA_ROOT):
        print(f"   ✓ MEDIA_ROOT exists")
        print(f"   Writable: {os.access(settings.MEDIA_ROOT, os.W_OK)}")
    else:
        print(f"   ✗ MEDIA_ROOT does not exist")

    parent_invitations = os.path.join(settings.MEDIA_ROOT, "parent_invitations")
    if os.path.exists(parent_invitations):
        print(f"   ✓ parent_invitations folder exists")
        print(f"   Writable: {os.access(parent_invitations, os.W_OK)}")

        # Count PDFs
        pdf_count = len([f for f in os.listdir(parent_invitations) if f.endswith('.pdf')])
        print(f"   PDF files: {pdf_count}")
    else:
        print(f"   ✗ parent_invitations folder does not exist")

    # 4. Check logo files
    print(f"\n4. LOGO FILES CHECK:")
    school_logo = os.path.join(settings.STATIC_ROOT, "imgs/school-logo.png")
    company_logo = os.path.join(settings.STATIC_ROOT, "imgs/brand/icon.png")

    print(f"   School logo: {school_logo}")
    print(f"   Exists: {os.path.exists(school_logo)}")

    print(f"   Company logo: {company_logo}")
    print(f"   Exists: {os.path.exists(company_logo)}")

    # 5. Check database
    print(f"\n5. DATABASE CHECK:")
    credentials_count = ParentAccountCredential.objects.count()
    parents_count = ParentProfile.objects.count()

    print(f"   Parent credentials: {credentials_count}")
    print(f"   Parent profiles: {parents_count}")

    if credentials_count > 0:
        sample = ParentAccountCredential.objects.first()
        print(f"\n   Sample credential:")
        print(f"   - Identifier: {sample.identifier}")
        print(f"   - Parent: {sample.parent.full_name if sample.parent else 'N/A'}")
        print(f"   - Organization: {sample.organization.name if sample.organization else 'N/A'}")

    print("\n" + "=" * 60)
    print("VERIFICATION COMPLETE")
    print("=" * 60)

if __name__ == "__main__":
    main()
