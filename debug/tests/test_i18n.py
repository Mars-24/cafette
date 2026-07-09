#!/usr/bin/env python
"""
Script de test pour vérifier la configuration i18n
"""
import os
import django

# Configuration de Django
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'cafette.settings')
django.setup()

from django.conf import settings
from django.utils import translation
from django.utils.translation import gettext as _

print("=" * 60)
print("Test de configuration i18n")
print("=" * 60)
print(f"\nLangue par défaut: {settings.LANGUAGE_CODE}")
print(f"Langues disponibles: {settings.LANGUAGES}")
print(f"USE_I18N: {settings.USE_I18N}")
print(f"LOCALE_PATHS: {settings.LOCALE_PATHS}")

# Test des traductions
print("\n" + "=" * 60)
print("Test des traductions")
print("=" * 60)

test_strings = [
    "Total Cards",
    "Total Balance",
    "Children",
    "Recent Recharges",
    "My Children",
    "Card Number",
]

for lang_code, lang_name in settings.LANGUAGES:
    print(f"\n--- {lang_name} ({lang_code}) ---")
    translation.activate(lang_code)
    for string in test_strings:
        translated = _(string)
        print(f"  {string:20} -> {translated}")

translation.deactivate()
print("\n" + "=" * 60)
print("Test terminé!")
print("=" * 60)
