#!/usr/bin/env python3
"""
Script pour tester la génération automatique lors de l'export
"""
import os
import sys
import django

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'cafette.settings')
django.setup()

from django.conf import settings
from organizations.models import ParentAccountCredential
from organizations.services.credentials_generator import generate_parent_invitation_pdf

folder = os.path.join(settings.MEDIA_ROOT, "parent_invitations")

print("=" * 80)
print("Test de la génération automatique lors de l'export")
print("=" * 80)

credentials = ParentAccountCredential.objects.all()
total = credentials.count()

print(f"\nNombre total de credentials: {total}\n")

generated_count = 0
exists_count = 0
error_count = 0

print("Simulation de l'export avec génération automatique:")
print("-" * 80)

for cred in credentials:
    parent = cred.parent
    identifier = cred.identifier
    password = cred.password

    pdf_filename = f"{identifier}_{parent.last_name}_{parent.first_name}.pdf"
    pdf_path = os.path.join(folder, pdf_filename)

    if os.path.exists(pdf_path):
        exists_count += 1
        print(f"✓ EXISTE: {pdf_filename}")
    else:
        print(f"⚙ GÉNÉRATION AUTOMATIQUE: {pdf_filename}...", end=" ")
        try:
            generated_path = generate_parent_invitation_pdf(identifier, password, parent)
            if os.path.exists(generated_path):
                generated_count += 1
                print("✓ OK")
            else:
                error_count += 1
                print("✗ ERREUR")
        except Exception as e:
            error_count += 1
            print(f"✗ ERREUR: {str(e)}")

print("-" * 80)
print(f"\nRésumé:")
print(f"  Total credentials: {total}")
print(f"  PDFs existants (non générés): {exists_count}")
print(f"  PDFs générés automatiquement: {generated_count}")
print(f"  Erreurs: {error_count}")
print(f"  Prêts pour export: {exists_count + generated_count}/{total}")

if generated_count > 0:
    print(f"\n✓ {generated_count} PDF(s) généré(s) automatiquement avec succès!")

if error_count > 0:
    print(f"\n⚠️  {error_count} erreur(s) rencontrée(s)")

print("\n" + "=" * 80)
