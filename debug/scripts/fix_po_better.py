#!/usr/bin/env python3
"""
Script pour corriger les erreurs de format multilignes dans le fichier django.po
"""

po_file = 'locale/fr/LC_MESSAGES/django.po'

with open(po_file, 'r', encoding='utf-8') as f:
    lines = f.readlines()

corrected_lines = []
i = 0
while i < len(lines):
    line = lines[i]
    corrected_lines.append(line)

    # Si on trouve un msgstr ""
    if line.strip() == 'msgstr ""':
        # Regarder la ligne suivante
        if i + 1 < len(lines) and lines[i + 1].strip().startswith('"\\n"'):
            # Remonter pour trouver le msgid correspondant
            j = i - 1
            while j >= 0 and not lines[j].strip().startswith('msgid'):
                j -= 1

            # Vérifier si le msgid ne commence PAS par "\\n"
            if j >= 0:
                # Chercher si le msgid commence directement par du texte sans \n
                k = j
                found_start = False
                while k <= i:
                    if lines[k].strip().startswith('msgid'):
                        # Vérifier la ligne suivante du msgid
                        if k + 1 < len(lines) and not lines[k + 1].strip().startswith('"\\n"'):
                            if lines[k + 1].strip().startswith('"') and lines[k + 1].strip() != '""':
                                found_start = True
                        break
                    k += 1

                # Si le msgid ne commence pas par \n mais le msgstr oui, on corrige
                if found_start:
                    # Remplacer msgstr ""\n"\\n" par msgstr ""
                    # et garder le reste sur la même ligne
                    i += 1
                    if i < len(lines) and lines[i].strip().startswith('"\\n"'):
                        # Supprimer le \n au début
                        next_line = lines[i].strip()[4:]  # Enlever "\\n"
                        if next_line:
                            corrected_lines.append('"' + next_line + '\n')
                        i += 1
                        continue

    i += 1

with open(po_file, 'w', encoding='utf-8') as f:
    f.writelines(corrected_lines)

print(f"✅ Fichier {po_file} corrigé avec succès!")
print(f"   {len(corrected_lines)} lignes traitées")
