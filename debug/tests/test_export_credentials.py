#!/usr/bin/env python3
"""
Script pour tester l'export des credentials parents localement
"""
import os
import sys
import django
import zipfile
from io import BytesIO

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'cafette.settings')
django.setup()

from django.conf import settings
from organizations.models import ParentAccountCredential

print("=" * 80)
print("Test de l'export des credentials parents")
print("=" * 80)

# Simulate the export function
folder = os.path.join(settings.MEDIA_ROOT, "parent_invitations")
credentials = ParentAccountCredential.objects.all().select_related("parent").prefetch_related("parent__families__students__classroom")

total = credentials.count()
print(f"\nNombre total de credentials: {total}\n")

if total == 0:
    print("⚠️  Aucun credential à exporter")
    sys.exit(0)

zip_buffer = BytesIO()
processed_count = 0
error_count = 0
missing_count = 0

print("Début de l'export...")
print("-" * 80)

try:
    with zipfile.ZipFile(zip_buffer, "w", zipfile.ZIP_DEFLATED) as zip_file:
        for cred in credentials:
            try:
                parent = cred.parent
                identifier = cred.identifier

                pdf_filename = f"{identifier}_{parent.last_name}_{parent.first_name}.pdf"
                pdf_path = os.path.join(folder, pdf_filename)

                if not os.path.exists(pdf_path):
                    missing_count += 1
                    print(f"✗ MANQUANT: {pdf_filename}")
                    continue

                # Read PDF file
                with open(pdf_path, "rb") as f:
                    pdf_bytes = f.read()

                # Get classroom
                classes = set()
                for family in parent.families.all():
                    for student in family.students.all():
                        classroom = student.classroom
                        if classroom and classroom.name:
                            classes.add(classroom.name)

                if not classes:
                    classes = {"Unassigned"}

                # Add to ZIP
                for class_name in classes:
                    safe_class_name = class_name.replace("/", "-")
                    zip_path = f"{safe_class_name}/{identifier}.pdf"
                    zip_file.writestr(zip_path, pdf_bytes)

                processed_count += 1
                print(f"✓ AJOUTÉ: {pdf_filename}")

            except Exception as e:
                error_count += 1
                print(f"✗ ERREUR: {pdf_filename} - {str(e)}")
                continue

    # Get ZIP info
    zip_buffer.seek(0)
    zip_size_bytes = len(zip_buffer.getvalue())
    zip_size_mb = zip_size_bytes / (1024 * 1024)

    print("-" * 80)
    print(f"\nRésumé de l'export:")
    print(f"  Total credentials: {total}")
    print(f"  PDFs exportés: {processed_count}")
    print(f"  PDFs manquants: {missing_count}")
    print(f"  Erreurs: {error_count}")
    print(f"\n📦 Taille du ZIP: {zip_size_mb:.2f} MB ({zip_size_bytes:,} bytes)")

    if zip_size_mb > 50:
        print(f"\n⚠️  ATTENTION: ZIP volumineux (> 50 MB)")
        print("   Solutions possibles:")
        print("   - Activer la compression gzip sur le serveur")
        print("   - Utiliser StreamingHttpResponse")
        print("   - Augmenter le timeout du serveur web")

    # Save test ZIP to check
    test_zip_path = "/tmp/test_parent_credentials.zip"
    with open(test_zip_path, "wb") as f:
        f.write(zip_buffer.getvalue())

    print(f"\n✓ ZIP de test sauvegardé: {test_zip_path}")
    print(f"  Vérifiez: unzip -l {test_zip_path}")

except Exception as e:
    print(f"\n✗ Erreur critique: {str(e)}")
    import traceback
    traceback.print_exc()

print("\n" + "=" * 80)
