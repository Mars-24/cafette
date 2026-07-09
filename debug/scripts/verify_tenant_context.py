#!/usr/bin/env python
"""
Vérifier le contexte d'organisation pour TenantManager
Usage: python manage.py shell < verify_tenant_context.py
"""

print("=" * 80)
print("DIAGNOSTIC: Contexte TenantManager")
print("=" * 80)

from organizations.models import ParentProfile, ParentAccountCredential, Family
from django.db import connection

# 1. Compter via SQL brut (bypass TenantManager)
print("\n📊 COMPTAGE VIA SQL BRUT (bypass TenantManager)\n")

with connection.cursor() as cursor:
    cursor.execute("SELECT COUNT(*) FROM organizations_parentprofile")
    parent_count_sql = cursor.fetchone()[0]

    cursor.execute("SELECT COUNT(*) FROM organizations_parentaccountcredential")
    cred_count_sql = cursor.fetchone()[0]

    cursor.execute("SELECT COUNT(*) FROM organizations_family")
    family_count_sql = cursor.fetchone()[0]

print(f"ParentProfile (SQL): {parent_count_sql}")
print(f"ParentAccountCredential (SQL): {cred_count_sql}")
print(f"Family (SQL): {family_count_sql}")

# 2. Compter via ORM (avec TenantManager)
print("\n📊 COMPTAGE VIA ORM (avec TenantManager)\n")

parent_count_orm = ParentProfile.objects.count()
cred_count_orm = ParentAccountCredential.objects.count()
family_count_orm = Family.objects.count()

print(f"ParentProfile (ORM): {parent_count_orm}")
print(f"ParentAccountCredential (ORM): {cred_count_orm}")
print(f"Family (ORM): {family_count_orm}")

# 3. Vérifier les TENANT_FILTER
print("\n" + "=" * 80)
print("TENANT_FILTER CONFIGURATION")
print("=" * 80)

print(f"\nParentProfile.TENANT_FILTER: {getattr(ParentProfile, 'TENANT_FILTER', 'NOT SET')}")
print(f"ParentAccountCredential.TENANT_FILTER: {getattr(ParentAccountCredential, 'TENANT_FILTER', 'NOT SET')}")
print(f"Family.TENANT_FILTER: {getattr(Family, 'TENANT_FILTER', 'NOT SET')}")

# 4. Vérifier les organizations dans la DB
print("\n" + "=" * 80)
print("ORGANIZATIONS DANS LA BASE")
print("=" * 80)

with connection.cursor() as cursor:
    cursor.execute("""
        SELECT id, name
        FROM organizations_organization
        LIMIT 10
    """)
    orgs = cursor.fetchall()

    print(f"\n{len(orgs)} organisation(s) trouvée(s):\n")
    for org_id, org_name in orgs:
        print(f"   ID: {org_id} | Nom: {org_name}")

# 5. Vérifier les organizations liées aux ParentProfile
print("\n" + "=" * 80)
print("ORGANIZATIONS LIÉES AUX PARENTS")
print("=" * 80)

with connection.cursor() as cursor:
    cursor.execute("""
        SELECT organization_id, COUNT(*) as parent_count
        FROM organizations_parentprofile
        GROUP BY organization_id
        ORDER BY parent_count DESC
        LIMIT 10
    """)

    org_parents = cursor.fetchall()
    print(f"\nDistribution des parents par organisation:\n")
    for org_id, count in org_parents:
        if org_id:
            cursor.execute("SELECT name FROM organizations_organization WHERE id = %s", [org_id])
            org_name = cursor.fetchone()
            org_name = org_name[0] if org_name else "UNKNOWN"
            print(f"   {org_name} (ID: {org_id}): {count} parents")
        else:
            print(f"   ⚠️  NULL organization: {count} parents")

# 6. Test: Essayer de récupérer un credential et son parent
print("\n" + "=" * 80)
print("TEST: Récupérer credential → parent → families")
print("=" * 80)

# Récupérer via SQL d'abord
with connection.cursor() as cursor:
    cursor.execute("""
        SELECT id, identifier, parent_id, organization_id
        FROM organizations_parentaccountcredential
        LIMIT 1
    """)
    cred_row = cursor.fetchone()

    if cred_row:
        cred_id, identifier, parent_id, org_id = cred_row
        print(f"\n✅ Credential (SQL):")
        print(f"   ID: {cred_id}")
        print(f"   Identifier: {identifier}")
        print(f"   Parent ID: {parent_id}")
        print(f"   Organization ID: {org_id}")

        # Maintenant essayer via ORM
        print(f"\n📋 Tentative via ORM:\n")

        try:
            # Sans filtrage d'organisation
            cred_orm = ParentAccountCredential.objects.filter(id=cred_id).first()
            if cred_orm:
                print(f"   ✅ Credential trouvé via ORM")
                print(f"      Identifier: {cred_orm.identifier}")
                print(f"      Parent: {cred_orm.parent}")

                if cred_orm.parent:
                    print(f"      Parent ID: {cred_orm.parent.id}")
                    print(f"      Parent Name: {cred_orm.parent.full_name}")

                    # Essayer d'accéder aux familles
                    families = cred_orm.parent.families.all()
                    print(f"      Familles (via ORM): {families.count()}")

                    # Vérifier via SQL
                    with connection.cursor() as cursor2:
                        cursor2.execute("""
                            SELECT COUNT(*)
                            FROM organizations_family_parents
                            WHERE parentprofile_id = %s
                        """, [parent_id])
                        family_count_sql = cursor2.fetchone()[0]
                        print(f"      Familles (via SQL): {family_count_sql}")

                        if family_count_sql > 0 and families.count() == 0:
                            print(f"\n      ⚠️  PROBLÈME DÉTECTÉ:")
                            print(f"         SQL trouve {family_count_sql} famille(s)")
                            print(f"         ORM trouve {families.count()} famille(s)")
                            print(f"         → TenantManager bloque l'accès!")
                else:
                    print(f"      ❌ Parent est None")
            else:
                print(f"   ❌ Credential PAS trouvé via ORM")

        except Exception as e:
            print(f"   ❌ Erreur ORM: {e}")
    else:
        print(f"\n❌ Aucun credential trouvé en SQL")

# 7. Solution proposée
print("\n" + "=" * 80)
print("SOLUTION PROPOSÉE")
print("=" * 80)

print("""
Si TenantManager bloque l'accès aux familles:

1. OPTION A: Désactiver temporairement le filtre dans credentials_generator.py

   from django.db import connection
   from organizations.models import Family

   # Bypass TenantManager
   family_ids = list(parent.families.through.objects.filter(
       parentprofile_id=parent.id
   ).values_list('family_id', flat=True))

   families = Family.objects.filter(id__in=family_ids)

2. OPTION B: S'assurer que l'organisation est correctement définie

   Dans export_parent_credentials():
   org = request.user.profile.current_organization

   # Définir le contexte d'organisation pour toute la session
   from django.db import connection
   connection.tenant = org

3. OPTION C: Utiliser unscoped() si disponible

   families = parent.families.unscoped().all()
""")

print("\n" + "=" * 80)
print("FIN DU DIAGNOSTIC")
print("=" * 80)
