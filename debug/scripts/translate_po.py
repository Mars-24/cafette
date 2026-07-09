import os
import polib
po = polib.pofile('django.po')
print("OK")
from deep_translator import GoogleTranslator


# Languages you want
LANGUAGES = {
    "fr": "french",
    # "es": "spanish",
    # "it": "italian",
    # "de": "german",
}

# Load source file
po = polib.pofile('django.po')

for lang_code in LANGUAGES.keys():
    print(f"Translating to {lang_code}...")

    translator = GoogleTranslator(source='en', target=lang_code)

    # Create a fresh copy so translations don't overwrite each other
    new_po = polib.pofile('django.po')

    for entry in new_po:
        if entry.msgid:
            try:
                entry.msgstr = translator.translate(entry.msgid)
            except Exception as e:
                print(f"Error translating '{entry.msgid}': {e}")
                entry.msgstr = entry.msgid  # fallback

    # Create correct Django path
    path = f'locale/{lang_code}/LC_MESSAGES'
    os.makedirs(path, exist_ok=True)

    # Save file
    new_po.save(f'{path}/django.po')

print("✅ All translations done.")