# Guide : Lier les cartes d'étudiants aux parents

Ce document explique comment utiliser les fonctions utilitaires pour gérer les liens entre les comptes de cartes d'étudiants et les profils de parents dans le shell Django.

## Accéder au shell Django

```bash
python manage.py shell
```

## Fonctions disponibles

### 1. `link_student_card_to_parent()` - Lier une carte individuelle

Lie le compte de carte d'un étudiant à un parent.

#### Utilisation basique

```python
from organizations.utils import link_student_card_to_parent
from organizations.models import ParentProfile, StudentProfile

# Récupérer le parent et l'étudiant par ID
parent = ParentProfile.objects.get(id='uuid-du-parent')
student = StudentProfile.objects.get(id='uuid-de-etudiant')

# Lier la carte de l'étudiant au parent
result = link_student_card_to_parent(parent, student)
```

#### Utilisation avec email

```python
# Récupérer par email
parent = ParentProfile.objects.get(email='parent@example.com')
student = StudentProfile.objects.get(email='etudiant@example.com')

link_student_card_to_parent(parent, student)
```

#### Utilisation avec nom

```python
# Récupérer par nom
parent = ParentProfile.objects.get(first_name='Jean', last_name='Dupont')
student = StudentProfile.objects.get(first_name='Marie', last_name='Dupont')

link_student_card_to_parent(parent, student)
```

#### Mode silencieux

```python
# Sans messages de confirmation
result = link_student_card_to_parent(parent, student, verbose=False)
print(result)  # {'status': 'success', 'message': '...', ...}
```

---

### 2. `link_family_students_to_parent()` - Lier tous les étudiants d'une famille

Lie automatiquement tous les comptes de cartes des étudiants d'une ou plusieurs familles à un parent.

#### Lier tous les étudiants de toutes les familles du parent

```python
from organizations.utils import link_family_students_to_parent
from organizations.models import ParentProfile

parent = ParentProfile.objects.get(email='parent@example.com')

# Lie automatiquement tous les enfants de toutes les familles
result = link_family_students_to_parent(parent)
```

#### Lier les étudiants d'une famille spécifique

```python
from organizations.models import Family

parent = ParentProfile.objects.get(email='parent@example.com')
family = Family.objects.get(name='Famille Dupont')

# Lie uniquement les enfants de cette famille
result = link_family_students_to_parent(parent, family=family)
```

#### Résultat détaillé

```python
result = link_family_students_to_parent(parent)

# Exemple de résultat:
# {
#     'success': ['Marie Dupont', 'Paul Dupont'],
#     'already_linked': ['Sophie Dupont'],
#     'no_card': ['Luc Dupont'],
#     'errors': []
# }
```

---

### 3. `unlink_student_card_from_parent()` - Délier une carte

Supprime le lien entre le compte de carte d'un étudiant et un parent.

#### Utilisation

```python
from organizations.utils import unlink_student_card_from_parent
from organizations.models import ParentProfile, StudentProfile

parent = ParentProfile.objects.get(email='parent@example.com')
student = StudentProfile.objects.get(email='etudiant@example.com')

# Délier la carte
result = unlink_student_card_from_parent(parent, student)
```

---

## Exemples pratiques

### Exemple 1 : Lier un parent à ses enfants via une famille

```python
from organizations.models import ParentProfile, Family
from organizations.utils import link_family_students_to_parent

# 1. Trouver le parent
parent = ParentProfile.objects.get(email='dupont.parent@email.com')

# 2. Vérifier ses familles
print(f"Familles: {parent.families.all()}")

# 3. Lier tous les enfants
result = link_family_students_to_parent(parent)

# 4. Vérifier les cartes liées
print(f"Cartes liées: {parent.card_accounts.count()}")
for card in parent.card_accounts.all():
    print(f"  - {card.card_number}: {card.holder_first_name} {card.holder_last_name}")
```

### Exemple 2 : Lier manuellement plusieurs enfants

```python
from organizations.utils import link_student_card_to_parent
from organizations.models import ParentProfile, StudentProfile

parent = ParentProfile.objects.get(email='parent@example.com')

# Liste d'emails d'étudiants
student_emails = [
    'marie.dupont@school.com',
    'paul.dupont@school.com',
    'sophie.dupont@school.com'
]

# Lier chaque étudiant
for email in student_emails:
    try:
        student = StudentProfile.objects.get(email=email)
        result = link_student_card_to_parent(parent, student)
    except StudentProfile.DoesNotExist:
        print(f"❌ Étudiant non trouvé: {email}")
```

### Exemple 3 : Lier tous les parents d'une organisation à leurs enfants

```python
from organizations.models import ParentProfile, Organization
from organizations.utils import link_family_students_to_parent

# Récupérer l'organisation
org = Organization.objects.get(name='Mon École')

# Récupérer tous les parents
parents = ParentProfile.objects.filter(organization=org)

print(f"Processing {parents.count()} parents...")

# Lier chaque parent à ses enfants
for parent in parents:
    print(f"\n👤 {parent.full_name}")
    result = link_family_students_to_parent(parent, verbose=True)
```

### Exemple 4 : Vérifier les cartes d'un parent

```python
from organizations.models import ParentProfile

parent = ParentProfile.objects.get(email='parent@example.com')

# Afficher toutes les cartes liées
print(f"Parent: {parent.full_name}")
print(f"Nombre de cartes: {parent.card_accounts.count()}\n")

for card in parent.card_accounts.all():
    print(f"📇 Carte: {card.card_number}")
    print(f"   Titulaire: {card.holder_first_name} {card.holder_last_name}")
    print(f"   Solde: {card.balance} FCFA")
    print(f"   Statut: {card.status}")

    # Trouver l'étudiant associé
    if hasattr(card, 'student') and card.student:
        student = card.student
        print(f"   Étudiant: {student.full_name}")
        print(f"   Classe: {student.classroom}")
    print()
```

### Exemple 5 : Supprimer toutes les liaisons d'un parent

```python
from organizations.models import ParentProfile

parent = ParentProfile.objects.get(email='parent@example.com')

# Méthode 1: Supprimer toutes les liaisons en une fois
parent.card_accounts.clear()
print(f"✅ Toutes les cartes ont été déliées de {parent.full_name}")

# Méthode 2: Supprimer une par une avec confirmation
from organizations.utils import unlink_student_card_from_parent

for card in parent.card_accounts.all():
    if hasattr(card, 'student') and card.student:
        unlink_student_card_from_parent(parent, card.student)
```

---

## Codes de retour

Toutes les fonctions retournent un dictionnaire avec les clés suivantes:

- `status`: `"success"`, `"error"`, ou `"info"`
- `message`: Message descriptif
- Clés additionnelles selon la fonction

### Exemple de gestion des erreurs

```python
result = link_student_card_to_parent(parent, student, verbose=False)

if result['status'] == 'success':
    print(f"✅ Succès: {result['message']}")
    print(f"   Carte: {result['card_number']}")
elif result['status'] == 'error':
    print(f"❌ Erreur: {result['message']}")
else:  # info
    print(f"ℹ️  Info: {result['message']}")
```

---

## Notes importantes

1. **Vérification automatique**: Les fonctions vérifient automatiquement si la carte est déjà liée pour éviter les doublons.

2. **Carte manquante**: Si un étudiant n'a pas de compte de carte, la fonction retourne une erreur avec un message explicite.

3. **Relations ManyToMany**: Un parent peut être lié à plusieurs cartes d'étudiants, et une carte peut être liée à plusieurs parents.

4. **Familles**: Les familles servent de regroupement logique mais ne sont pas obligatoires pour lier des cartes.

5. **Organisation**: Assurez-vous que le parent et l'étudiant appartiennent à la même organisation.

---

## Résolution de problèmes

### Problème: "Student does not have a card account"

**Solution**: Créer d'abord un compte de carte pour l'étudiant:

```python
from cards.models import CardAccount
from organizations.models import StudentProfile

student = StudentProfile.objects.get(email='student@example.com')

# Créer une carte pour l'étudiant
card = CardAccount.objects.create(
    organization=student.organization,
    card_number='CLR0001234',  # Numéro unique
    holder_type='student',
    holder_first_name=student.first_name,
    holder_last_name=student.last_name,
    status='active'
)

# Lier la carte à l'étudiant
student.card_account = card
student.save()
```

### Problème: "Parent profile not found"

**Solution**: Vérifier que le parent existe dans la base de données:

```python
from organizations.models import ParentProfile

# Lister tous les parents
ParentProfile.objects.all()

# Rechercher par email
ParentProfile.objects.filter(email__icontains='dupont')

# Rechercher par nom
ParentProfile.objects.filter(first_name='Jean', last_name='Dupont')
```

---

## Support

Pour toute question ou problème, consulter la documentation Django ou contacter l'administrateur système.
