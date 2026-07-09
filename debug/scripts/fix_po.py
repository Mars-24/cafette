#!/usr/bin/env python
"""
Script pour corriger les erreurs de format dans le fichier django.po
"""
import re

po_file = 'locale/fr/LC_MESSAGES/django.po'

with open(po_file, 'r', encoding='utf-8') as f:
    content = f.read()

# Fix the pattern: msgstr ""\n"..." should be msgstr "\n..."
# Remove the empty string at the start of msgstr when it starts with newline
content = re.sub(r'msgstr ""\n"\\n"', r'msgstr "\\n"', content)

with open(po_file, 'w', encoding='utf-8') as f:
    f.write(content)

print(f"✅ Fichier {po_file} corrigé avec succès!")
