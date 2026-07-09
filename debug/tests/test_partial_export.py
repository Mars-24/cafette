#!/usr/bin/env python3
"""
Script pour tester l'export partiel en supprimant temporairement un PDF
"""
import os
import sys
import django

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'cafette.settings')
django.setup()

from django.conf import settings
from organizations.models import ParentAccountCredential

folder = os.path.join(settings.MEDIA_ROOT, "parent_invitations")

credentials = ParentAccountCredential.objects.all()
total = credentials.count()

print("=" * 80)
print("Test de l'export partiel")
print("=" * 80)
print(f"\nNombre total de credentials: {total}\n")

if total == 0:
    print("⚠️  Aucun credential trouvé dans la base de données")
    sys.exit(0)

# Check current state
print("État actuel des PDFs:")
print("-" * 80)

for cred in credentials:
    parent = cred.parent
    identifier = cred.identifier

    pdf_filename = f"{identifier}_{parent.last_name}_{parent.first_name}.pdf"
    pdf_path = os.path.join(folder, pdf_filename)

    status = "✓ PRÉSENT" if os.path.exists(pdf_path) else "✗ MANQUANT"
    print(f"{status}: {pdf_filename}")

print("-" * 80)
print("\nPour tester l'export partiel:")
print("1. Supprimez temporairement un PDF du dossier")
print("2. Essayez d'exporter depuis l'interface web")
print("3. Vérifiez que l'export contient les PDFs présents")
print("4. Vérifiez que le message indique le nombre de PDFs manquants")
print("\n" + "=" * 80)
