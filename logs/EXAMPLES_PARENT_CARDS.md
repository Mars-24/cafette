# Exemples Pratiques - Liaison Parent-Carte

## 🎯 Scénarios Réels

### Scénario 1 : Configuration Initiale d'une École

**Contexte** : Vous venez d'importer 500 familles avec 1200 élèves et leurs parents.

**Solution** : Synchronisation automatique

```bash
# Exécuter le script de synchronisation
python manage.py shell < sync_family_cards.py
```

**Résultat attendu** :
```
📊 Total de familles: 500
👨‍👩‍👧‍👦 Familles traitées: 500
👥 Parents mis à jour: 750
📇 Cartes nouvellement liées: 1200
✅ SUCCÈS: 1200 nouvelle(s) liaison(s) créée(s)
```

---

### Scénario 2 : Nouveau Parent Rejoint une Famille

**Contexte** : Un nouveau parent (belle-mère/beau-père) doit avoir accès aux cartes des enfants.

**Solution** : Liaison manuelle

```python
# Dans le shell Django
from organizations.models import Family, ParentProfile
from organizations.utils import link_family_students_to_parent

# 1. Récupérer la famille
family = Family.objects.get(name='Famille Dupont')

# 2. Créer ou récupérer le nouveau parent
new_parent = ParentProfile.objects.create(
    organization=family.organization,
    first_name='Marie',
    last_name='Dupont',
    email='marie.dupont@email.com'
)

# 3. Ajouter le parent à la famille
family.parents.add(new_parent)

# 4. Lier les cartes des enfants
result = link_family_students_to_parent(new_parent, family)
```

**Résultat** :
```python
# {
#     'success': ['Paul Dupont', 'Sophie Dupont'],
#     'already_linked': [],
#     'no_card': [],
#     'errors': []
# }
```

---

### Scénario 3 : Nouvel Étudiant dans une Famille Existante

**Contexte** : Un nouvel enfant arrive dans une famille qui a déjà des parents configurés.

**Solution** : Ajouter l'étudiant puis re-synchroniser

```python
from organizations.models import Family, StudentProfile
from cards.models import CardAccount

# 1. Récupérer la famille
family = Family.objects.get(name='Famille Martin')

# 2. Créer l'étudiant
new_student = StudentProfile.objects.create(
    organization=family.organization,
    first_name='Lucas',
    last_name='Martin',
    email='lucas.martin@school.com'
)

# 3. Créer sa carte
card = CardAccount.objects.create(
    organization=family.organization,
    card_number='CLR0099999',
    holder_type='student',
    holder_first_name='Lucas',
    holder_last_name='Martin',
    status='active'
)

# 4. Lier la carte à l'étudiant
new_student.card_account = card
new_student.save()

# 5. Ajouter l'étudiant à la famille
family.students.add(new_student)

# 6. Re-synchroniser (automatique pour tous les parents)
from organizations.utils import link_family_students_to_parent

for parent in family.parents.all():
    link_family_students_to_parent(parent, family)
```

**Alternative rapide** :
```bash
# Juste re-exécuter le script global
python manage.py shell < sync_family_cards.py
```

---

### Scénario 4 : Parent avec Enfants dans Plusieurs Familles

**Contexte** : Un parent divorcé a des enfants dans deux familles différentes (famille avec ex-conjoint + nouvelle famille).

**Solution** : Liaison automatique multi-familles

```python
from organizations.models import ParentProfile, Family
from organizations.utils import link_family_students_to_parent

# Récupérer le parent
parent = ParentProfile.objects.get(email='jean.dupont@email.com')

# Vérifier ses familles
print(f"Familles de {parent.full_name}:")
for family in parent.families.all():
    print(f"  - {family.name}")
    print(f"    Étudiants: {family.students.count()}")

# Lier automatiquement TOUTES les familles
result = link_family_students_to_parent(parent)

# Afficher le résumé
print(f"\n✅ Cartes liées: {len(result['success'])}")
for student in result['success']:
    print(f"   - {student}")
```

**Exemple de sortie** :
```
Familles de Jean Dupont:
  - Famille Dupont-Bernard
    Étudiants: 2
  - Famille Dupont-Leroy
    Étudiants: 1

✅ Cartes liées: 3
   - Marie Dupont
   - Paul Dupont
   - Emma Dupont
```

---

### Scénario 5 : Vérifier les Liaisons Avant Rentrée Scolaire

**Contexte** : Avant la rentrée, vérifier que tous les parents peuvent accéder aux cartes de leurs enfants.

**Solution** : Script de vérification complet

```python
from organizations.models import ParentProfile, Family, StudentProfile
from django.db.models import Count
from cards.models import CardAccount

print("=" * 80)
print("RAPPORT DE VÉRIFICATION - LIAISONS PARENT-CARTE")
print("=" * 80)

# 1. Statistiques générales
total_families = Family.objects.count()
total_parents = ParentProfile.objects.count()
total_students = StudentProfile.objects.count()
total_cards = CardAccount.objects.count()

print(f"\n📊 STATISTIQUES GÉNÉRALES")
print(f"   Familles: {total_families}")
print(f"   Parents: {total_parents}")
print(f"   Étudiants: {total_students}")
print(f"   Cartes: {total_cards}")

# 2. Parents sans cartes
parents_without_cards = ParentProfile.objects.annotate(
    card_count=Count('card_accounts')
).filter(card_count=0)

print(f"\n⚠️  PARENTS SANS CARTES: {parents_without_cards.count()}")
if parents_without_cards.exists():
    for parent in parents_without_cards[:10]:
        families = parent.families.count()
        print(f"   - {parent.full_name} ({parent.email}) - {families} famille(s)")

# 3. Étudiants sans carte
students_without_cards = StudentProfile.objects.filter(card_account__isnull=True)

print(f"\n⚠️  ÉTUDIANTS SANS CARTE: {students_without_cards.count()}")
if students_without_cards.exists():
    for student in students_without_cards[:10]:
        print(f"   - {student.full_name} ({student.email})")

# 4. Familles sans parents
families_without_parents = Family.objects.annotate(
    parent_count=Count('parents')
).filter(parent_count=0)

print(f"\n⚠️  FAMILLES SANS PARENTS: {families_without_parents.count()}")
if families_without_parents.exists():
    for family in families_without_parents[:10]:
        print(f"   - {family.name} ({family.students.count()} étudiants)")

# 5. Familles sans étudiants
families_without_students = Family.objects.annotate(
    student_count=Count('students')
).filter(student_count=0)

print(f"\n⚠️  FAMILLES SANS ÉTUDIANTS: {families_without_students.count()}")

# 6. Top parents par nombre de cartes
top_parents = ParentProfile.objects.annotate(
    card_count=Count('card_accounts')
).filter(card_count__gt=0).order_by('-card_count')[:10]

print(f"\n✅ TOP 10 PARENTS PAR NOMBRE DE CARTES")
for parent in top_parents:
    print(f"   {parent.full_name}: {parent.card_count} carte(s)")

print("\n" + "=" * 80)

# 7. Recommandations
if parents_without_cards.count() > 0 or students_without_cards.count() > 0:
    print("\n💡 RECOMMANDATIONS:")
    if parents_without_cards.count() > 0:
        print(f"   • Vérifier les {parents_without_cards.count()} parents sans cartes")
        print(f"     Commande: python manage.py shell < sync_family_cards.py")
    if students_without_cards.count() > 0:
        print(f"   • Créer des cartes pour les {students_without_cards.count()} étudiants")
else:
    print("\n✅ TOUT EST EN ORDRE!")
```

---

### Scénario 6 : Migration Depuis un Ancien Système

**Contexte** : Migration depuis un ancien système avec des données partielles.

**Solution** : Import progressif avec vérifications

```python
from organizations.models import Organization, Family, ParentProfile, StudentProfile
from cards.models import CardAccount
import csv

org = Organization.objects.get(name='Mon École')

print("IMPORT ET LIAISON PROGRESSIVE")
print("=" * 80)

# Étape 1 : Importer les familles (si pas déjà fait)
print("\n1. Import des familles...")
# Supposons qu'on a un CSV avec les familles

# Étape 2 : Importer les parents
print("\n2. Import des parents...")
with open('parents.csv', 'r', encoding='utf-8') as f:
    reader = csv.DictReader(f)
    for row in reader:
        parent, created = ParentProfile.objects.get_or_create(
            email=row['email'],
            defaults={
                'organization': org,
                'first_name': row['first_name'],
                'last_name': row['last_name'],
            }
        )

        # Ajouter à la famille
        if row.get('family_name'):
            family = Family.objects.get(name=row['family_name'])
            family.parents.add(parent)

        if created:
            print(f"   ✅ Créé: {parent.full_name}")
        else:
            print(f"   ℹ️  Existe: {parent.full_name}")

# Étape 3 : Importer les étudiants
print("\n3. Import des étudiants...")
with open('students.csv', 'r', encoding='utf-8') as f:
    reader = csv.DictReader(f)
    for row in reader:
        student, created = StudentProfile.objects.get_or_create(
            email=row['email'],
            defaults={
                'organization': org,
                'first_name': row['first_name'],
                'last_name': row['last_name'],
            }
        )

        # Ajouter à la famille
        if row.get('family_name'):
            family = Family.objects.get(name=row['family_name'])
            family.students.add(student)

        # Créer la carte si elle n'existe pas
        if not hasattr(student, 'card_account') or not student.card_account:
            card = CardAccount.objects.create(
                organization=org,
                card_number=row['card_number'],
                holder_type='student',
                holder_first_name=student.first_name,
                holder_last_name=student.last_name,
                status='active'
            )
            student.card_account = card
            student.save()
            print(f"   ✅ Créé: {student.full_name} + carte {card.card_number}")
        else:
            print(f"   ℹ️  Existe: {student.full_name}")

# Étape 4 : Synchronisation finale
print("\n4. Synchronisation des liaisons...")
print("   Exécuter: python manage.py shell < sync_family_cards.py")
```

---

### Scénario 7 : Correction d'Erreurs de Liaison

**Contexte** : Un parent signale qu'il ne voit pas les cartes de ses enfants.

**Solution** : Diagnostic et correction

```python
from organizations.models import ParentProfile
from organizations.utils import link_family_students_to_parent

# 1. Identifier le parent
parent = ParentProfile.objects.get(email='parent.probleme@email.com')

print(f"Diagnostic pour: {parent.full_name}\n")

# 2. Vérifier ses familles
families = parent.families.all()
print(f"Familles: {families.count()}")

if families.count() == 0:
    print("❌ PROBLÈME: Le parent n'est dans aucune famille!")
    print("SOLUTION: Ajouter le parent à une famille")
else:
    for family in families:
        print(f"\n  Famille: {family.name}")
        print(f"  Parents: {family.parents.count()}")
        print(f"  Étudiants: {family.students.count()}")

        # Lister les étudiants
        for student in family.students.all():
            print(f"    - {student.full_name}", end='')
            if hasattr(student, 'card_account') and student.card_account:
                print(f" ✅ Carte: {student.card_account.card_number}")
            else:
                print(f" ❌ PAS DE CARTE")

# 3. Vérifier les cartes actuellement liées
current_cards = parent.card_accounts.count()
print(f"\n📇 Cartes actuellement liées: {current_cards}")

# 4. Re-synchroniser
print("\n🔄 Re-synchronisation...")
result = link_family_students_to_parent(parent)

print(f"\n✅ Résultat:")
print(f"   Nouvelles liaisons: {len(result['success'])}")
print(f"   Déjà liées: {len(result['already_linked'])}")
print(f"   Sans carte: {len(result['no_card'])}")

# 5. Vérification finale
final_cards = parent.card_accounts.count()
print(f"\n📊 Cartes après synchronisation: {final_cards}")
```

---

### Scénario 8 : Génération de Rapports pour l'Administration

**Contexte** : L'administration veut un rapport des parents actifs.

**Solution** : Script de rapport complet

```python
from organizations.models import ParentProfile, Organization
from django.db.models import Count
import csv
from datetime import datetime

org = Organization.objects.get(name='Mon École')

# Récupérer tous les parents avec leurs statistiques
parents = ParentProfile.objects.filter(
    organization=org
).annotate(
    card_count=Count('card_accounts'),
    family_count=Count('families')
).order_by('last_name', 'first_name')

# Créer le fichier CSV
filename = f"rapport_parents_{datetime.now().strftime('%Y%m%d')}.csv"

with open(filename, 'w', newline='', encoding='utf-8-sig') as f:
    writer = csv.writer(f)

    # En-têtes
    writer.writerow([
        'Nom',
        'Prénom',
        'Email',
        'Téléphone',
        'Nombre de Familles',
        'Nombre de Cartes',
        'Statut',
        'Solde Total FCFA'
    ])

    # Données
    for parent in parents:
        # Calculer le solde total
        total_balance = sum(
            card.balance
            for card in parent.card_accounts.all()
        )

        # Statut
        if parent.card_count > 0:
            status = 'Actif'
        elif parent.family_count > 0:
            status = 'Sans carte'
        else:
            status = 'Sans famille'

        writer.writerow([
            parent.last_name,
            parent.first_name,
            parent.email,
            parent.phone_number or '',
            parent.family_count,
            parent.card_count,
            status,
            total_balance
        ])

print(f"✅ Rapport généré: {filename}")
print(f"   Total parents: {parents.count()}")
print(f"   Parents actifs: {parents.filter(card_count__gt=0).count()}")
```

---

## 🎓 Conseils et Bonnes Pratiques

### ✅ À FAIRE

1. **Toujours synchroniser après des imports massifs**
   ```bash
   python manage.py shell < sync_family_cards.py
   ```

2. **Vérifier régulièrement l'intégrité des données**
   ```python
   # Étudiants sans carte
   StudentProfile.objects.filter(card_account__isnull=True).count()

   # Parents sans carte
   ParentProfile.objects.annotate(c=Count('card_accounts')).filter(c=0).count()
   ```

3. **Documenter les cas particuliers**
   - Familles recomposées
   - Tuteurs légaux
   - Parents séparés

### ❌ À ÉVITER

1. **Ne pas créer de liaisons manuellement en SQL**
   ❌ Utiliser les fonctions Python pour garantir l'intégrité

2. **Ne pas ignorer les erreurs de synchronisation**
   ❌ Toujours vérifier les logs et corriger les problèmes

3. **Ne pas dupliquer les cartes**
   ❌ Utiliser `get_or_create` pour éviter les doublons

---

**Ces exemples couvrent les cas d'usage les plus courants. Pour des scénarios spécifiques, consulter la documentation complète.**
