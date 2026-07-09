#!/usr/bin/env python3
"""
Script pour régénérer les PDFs d'invitation des parents manquants
"""
import os
import sys
import django

# Setup Django
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'cafette.settings')
django.setup()

from django.conf import settings
from organizations.models import ParentAccountCredential
from organizations.services.credentials_generator import generate_parent_invitation_pdf

def main():
    print("=" * 80)
    print("Régénération des PDFs d'invitation des parents")
    print("=" * 80)

    folder = os.path.join(settings.MEDIA_ROOT, "parent_invitations")

    # Ensure folder exists
    os.makedirs(folder, exist_ok=True)
    print(f"\n✓ Dossier: {folder}\n")

    credentials = ParentAccountCredential.objects.select_related('parent').all()

    total = credentials.count()
    regenerated = 0
    skipped = 0
    errors = 0

    print(f"Nombre total de credentials: {total}\n")
    print("Traitement des credentials:")
    print("-" * 80)

    for cred in credentials:
        try:
            parent = cred.parent
            identifier = cred.identifier
            password = cred.password

            pdf_filename = f"{identifier}_{parent.last_name}_{parent.first_name}.pdf"
            pdf_path = os.path.join(folder, pdf_filename)

            # Check if PDF already exists
            if os.path.exists(pdf_path):
                skipped += 1
                print(f"⊘ EXISTE DÉJÀ: {pdf_filename}")
                continue

            # Generate PDF
            print(f"⚙ GÉNÉRATION: {pdf_filename}...", end=" ")
            generated_path = generate_parent_invitation_pdf(identifier, password, parent)

            if os.path.exists(generated_path):
                regenerated += 1
                print("✓ OK")
            else:
                errors += 1
                print("✗ ERREUR")

        except Exception as e:
            errors += 1
            print(f"✗ ERREUR: {str(e)}")

    print("-" * 80)
    print(f"\nRésumé:")
    print(f"  Total: {total}")
    print(f"  PDFs régénérés: {regenerated}")
    print(f"  PDFs existants (ignorés): {skipped}")
    print(f"  Erreurs: {errors}")

    if regenerated > 0:
        print(f"\n✓ {regenerated} PDF(s) régénéré(s) avec succès!")

    if errors > 0:
        print(f"\n⚠️  {errors} erreur(s) rencontrée(s)")

    print("\n" + "=" * 80)

if __name__ == "__main__":
    main()
