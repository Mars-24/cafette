# Démarrage rapide - Liaison Parent-Carte

## 🎯 Objectif

Lier les comptes de cartes des étudiants aux profils de leurs parents pour qu'ils puissent consulter les transactions et recharger les cartes.

## 🚀 Deux méthodes disponibles

### Méthode 1 : Synchronisation automatique par familles (RECOMMANDÉ)

**Le plus simple** : Synchronise automatiquement toutes les familles en une seule commande.

```bash
python manage.py shell < sync_family_cards.py
```

✅ **Avantages** :
- Traite toutes les familles automatiquement
- Pas besoin de code Python
- Rapport détaillé avec statistiques
- Idempotent (peut être exécuté plusieurs fois)

📖 **Documentation complète** : [SYNC_FAMILY_CARDS_GUIDE.md](./SYNC_FAMILY_CARDS_GUIDE.md)

---

### Méthode 2 : Liaison manuelle dans le shell Django

**Plus de contrôle** : Utilise des fonctions Python pour des liaisons personnalisées.

#### Dans le shell Django

```bash
python manage.py shell
```

### Lier un parent à un enfant

```python
from organizations.utils import link_student_card_to_parent
from organizations.models import ParentProfile, StudentProfile

# Par email
parent = ParentProfile.objects.get(email='parent@example.com')
student = StudentProfile.objects.get(email='student@example.com')

link_student_card_to_parent(parent, student)
# ✅ Successfully linked card 'CLR0001234' (Student: Marie Dupont) to parent 'Jean Dupont'
```

### Lier tous les enfants d'une famille

```python
from organizations.utils import link_family_students_to_parent

parent = ParentProfile.objects.get(email='parent@example.com')

link_family_students_to_parent(parent)
# ✅ Successfully linked: 3
# ℹ️  Already linked: 1
# ⚠️  No card account: 0
# ❌ Errors: 0
```

## 📚 Fonctions disponibles

| Fonction | Description |
|----------|-------------|
| `link_student_card_to_parent(parent, student)` | Lie la carte d'un étudiant à un parent |
| `link_family_students_to_parent(parent, family=None)` | Lie toutes les cartes des étudiants d'une/plusieurs famille(s) |
| `unlink_student_card_from_parent(parent, student)` | Supprime le lien entre une carte et un parent |

## 📖 Documentation complète

Voir [LINK_PARENT_STUDENT_CARDS.md](./LINK_PARENT_STUDENT_CARDS.md) pour :
- Exemples détaillés
- Cas d'usage avancés
- Résolution de problèmes
- Scripts batch

## 🧪 Tester

```bash
python manage.py shell < test_link_cards.py
```

## 💡 Exemples courants

### Lier par ID
```python
parent = ParentProfile.objects.get(id='uuid-du-parent')
student = StudentProfile.objects.get(id='uuid-de-etudiant')
link_student_card_to_parent(parent, student)
```

### Lier par nom
```python
parent = ParentProfile.objects.get(first_name='Jean', last_name='Dupont')
student = StudentProfile.objects.get(first_name='Marie', last_name='Dupont')
link_student_card_to_parent(parent, student)
```

### Lier tous les parents d'une organisation
```python
from organizations.models import Organization

org = Organization.objects.get(name='Mon École')
parents = ParentProfile.objects.filter(organization=org)

for parent in parents:
    link_family_students_to_parent(parent)
```

### Vérifier les cartes d'un parent
```python
parent = ParentProfile.objects.get(email='parent@example.com')

print(f"Cartes liées: {parent.card_accounts.count()}")
for card in parent.card_accounts.all():
    print(f"  - {card.card_number}: {card.holder_first_name} {card.balance} FCFA")
```

## ⚠️ Important

1. L'étudiant doit avoir un `card_account` avant de pouvoir le lier
2. Le parent et l'étudiant doivent appartenir à la même organisation
3. Les fonctions vérifient automatiquement les doublons
4. Un parent peut avoir plusieurs cartes liées
5. Une carte peut être liée à plusieurs parents

## 🆘 Aide

Si vous rencontrez des problèmes, consultez la section "Résolution de problèmes" dans [LINK_PARENT_STUDENT_CARDS.md](./LINK_PARENT_STUDENT_CARDS.md).
