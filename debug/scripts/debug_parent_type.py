#!/usr/bin/env python
"""
Debug : Vérifier le type exact de parent dans ParentAccountCredential
Usage: python manage.py shell < debug_parent_type.py
"""

print("=" * 80)
print("DEBUG: Type de Parent dans ParentAccountCredential")
print("=" * 80)

from organizations.models import ParentProfile, ParentAccountCredential

# Récupérer le credential de AWONA
cred = ParentAccountCredential.objects.filter(identifier='CLRPA00350').first()

if cred:
    print(f"\n✅ Credential: {cred.identifier}")
    print(f"   Credential.parent: {cred.parent}")
    print(f"   Type: {type(cred.parent)}")
    print(f"   Type name: {type(cred.parent).__name__}")

    # Vérifier si c'est None ou un objet
    if cred.parent is None:
        print(f"\n   ❌ parent est None!")
    else:
        print(f"\n   ✅ parent existe")

        # Vérifier si c'est un ParentProfile
        if isinstance(cred.parent, ParentProfile):
            print(f"   ✅ C'est un ParentProfile")

            parent = cred.parent
            print(f"\n   Détails du parent:")
            print(f"      ID: {parent.id}")
            print(f"      Nom: {parent.full_name}")
            print(f"      Email: {parent.email}")
            print(f"      Organization: {parent.organization}")

            # Vérifier s'il est dans la table
            try:
                db_parent = ParentProfile.objects.get(id=parent.id)
                print(f"\n   ✅ Parent trouvé dans la base!")
                print(f"      Familles: {db_parent.families.count()}")
            except ParentProfile.DoesNotExist:
                print(f"\n   ❌ Parent PAS dans la table ParentProfile!")
        else:
            print(f"   ❌ Ce n'est PAS un ParentProfile!")
            print(f"   Type réel: {type(cred.parent)}")

# Comparer avec le count total
print(f"\n" + "=" * 80)
print(f"COMPARAISON")
print(f"=" * 80)

total_creds = ParentAccountCredential.objects.count()
total_parents = ParentProfile.objects.count()

print(f"\nCredentials: {total_creds}")
print(f"ParentProfiles: {total_parents}")

# Essayer de compter via la relation inverse
creds_with_parent = 0
for c in ParentAccountCredential.objects.all()[:10]:
    if c.parent and c.parent.id:
        creds_with_parent += 1

print(f"\nÉchantillon de 10 credentials:")
print(f"   Avec parent.id: {creds_with_parent}/10")

# Essayer de récupérer directement tous les ParentProfile
print(f"\n" + "=" * 80)
print(f"TENTATIVE DE RÉCUPÉRATION DIRECTE")
print(f"=" * 80)

try:
    parents = list(ParentProfile.objects.all()[:5])
    print(f"\n✅ {len(parents)} ParentProfile(s) récupéré(s)")
    for p in parents:
        print(f"   - {p.full_name}")
except Exception as e:
    print(f"\n❌ Erreur: {e}")

# Vérifier la table via raw SQL
print(f"\n" + "=" * 80)
print(f"VÉRIFICATION TABLES (via Django)")
print(f"=" * 80)

from django.db import connection

with connection.cursor() as cursor:
    # Vérifier si la table existe
    cursor.execute("""
        SELECT table_name
        FROM information_schema.tables
        WHERE table_schema = 'public'
        AND table_name LIKE '%parent%'
    """)

    tables = cursor.fetchall()
    print(f"\nTables contenant 'parent':")
    for table in tables:
        print(f"   - {table[0]}")

    # Compter les lignes dans organizations_parentprofile
    try:
        cursor.execute("SELECT COUNT(*) FROM organizations_parentprofile")
        count = cursor.fetchone()[0]
        print(f"\nLignes dans organizations_parentprofile: {count}")
    except Exception as e:
        print(f"\n❌ Erreur lecture table: {e}")

print(f"\n" + "=" * 80)
