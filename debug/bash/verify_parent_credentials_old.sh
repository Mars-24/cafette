#!/bin/bash

# Script pour vérifier les credentials des parents et les PDFs manquants

echo "==================================================="
echo "Vérification des credentials des parents"
echo "==================================================="

source venv/bin/activate

python3 << 'EOF'
import os
import django

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'cafette.settings')
django.setup()

from django.conf import settings
from organizations.models import ParentAccountCredential

folder = os.path.join(settings.MEDIA_ROOT, "parent_invitations")

credentials = ParentAccountCredential.objects.all()

total = credentials.count()
missing = 0
found = 0

print(f"\nNombre total de credentials: {total}")
print(f"Dossier de stockage: {folder}\n")

if not os.path.exists(folder):
    print(f"⚠️  Le dossier {folder} n'existe pas!\n")
else:
    print("✓ Le dossier existe\n")

print("Vérification des PDFs:")
print("-" * 80)

for cred in credentials:
    parent = cred.parent
    identifier = cred.identifier

    pdf_filename = f"{identifier}_{parent.last_name}_{parent.first_name}.pdf"
    pdf_path = os.path.join(folder, pdf_filename)

    if os.path.exists(pdf_path):
        found += 1
        print(f"✓ {pdf_filename}")
    else:
        missing += 1
        print(f"✗ MANQUANT: {pdf_filename}")

print("-" * 80)
print(f"\nRésumé:")
print(f"  PDFs trouvés: {found}/{total}")
print(f"  PDFs manquants: {missing}/{total}")

if missing > 0:
    print(f"\n⚠️  {missing} PDF(s) manquant(s) - le téléchargement peut être incomplet!")
else:
    print(f"\n✓ Tous les PDFs sont présents")

EOF

echo ""
echo "==================================================="
echo "Vérification terminée"
echo "==================================================="
