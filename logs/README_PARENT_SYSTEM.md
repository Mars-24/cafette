# 🎯 Système Parent-Carte : Guide Complet

> **Système de gestion des liaisons entre parents et cartes d'étudiants**
>
> Permet aux parents de consulter les transactions, recharger les cartes et suivre les dépenses de leurs enfants.

---

## 🚀 Démarrage Ultra-Rapide (30 secondes)

```bash
# Tout synchroniser en une commande
./sync_parents.sh sync
```

**C'est fait !** ✅ Tous les parents sont maintenant liés aux cartes de leurs enfants.

---

## 📚 Documentation Complète

### 📖 Index Principal

👉 **[INDEX_PARENT_CARDS.md](./INDEX_PARENT_CARDS.md)** - Navigation complète de toute la documentation

### 🎓 Guides par Niveau

| Niveau | Guide | Temps | Description |
|--------|-------|-------|-------------|
| 🟢 **Débutant** | [QUICK_START](./QUICK_START_PARENT_CARDS.md) | 5 min | Premiers pas et commandes de base |
| 🟡 **Intermédiaire** | [EXAMPLES](./EXAMPLES_PARENT_CARDS.md) | 30 min | 8 scénarios réels détaillés |
| 🔴 **Avancé** | [LINK_CARDS](./LINK_PARENT_STUDENT_CARDS.md) | 1h | Documentation complète des fonctions |
| ⚫ **Expert** | [SUMMARY](./PARENT_CARDS_SUMMARY.md) | 2h | Architecture et code source |

### 🛠️ Guides Techniques

| Guide | Description |
|-------|-------------|
| [SYNC_GUIDE](./SYNC_FAMILY_CARDS_GUIDE.md) | Script de synchronisation automatique |
| [INDEX](./INDEX_PARENT_CARDS.md) | Navigation et recherche rapide |

---

## 🎯 Cas d'Usage Principaux

### 1️⃣ Configuration Initiale d'une École

**Situation** : Nouvelle installation, 500 familles à configurer

**Solution** :
```bash
./sync_parents.sh sync
```

**Résultat** : Toutes les familles synchronisées automatiquement

📖 [EXAMPLES](./EXAMPLES_PARENT_CARDS.md) - Scénario 1

---

### 2️⃣ Ajout d'un Nouveau Parent

**Situation** : Un nouveau parent (beau-parent, tuteur) rejoint une famille

**Solution** :
```python
from organizations.utils import link_family_students_to_parent
from organizations.models import ParentProfile, Family

parent = ParentProfile.objects.get(email='nouveau@email.com')
family = Family.objects.get(name='Famille Dupont')

family.parents.add(parent)
link_family_students_to_parent(parent, family)
```

📖 [EXAMPLES](./EXAMPLES_PARENT_CARDS.md) - Scénario 2

---

### 3️⃣ Nouvel Étudiant dans une Famille

**Situation** : Un enfant arrive dans une famille existante

**Solution** :
```bash
# Après avoir ajouté l'étudiant et créé sa carte
./sync_parents.sh sync
```

📖 [EXAMPLES](./EXAMPLES_PARENT_CARDS.md) - Scénario 3

---

### 4️⃣ Parent Signale un Problème

**Situation** : "Je ne vois pas les cartes de mes enfants"

**Solution** :
```python
# Diagnostic et correction automatique
from organizations.models import ParentProfile
from organizations.utils import link_family_students_to_parent

parent = ParentProfile.objects.get(email='parent@email.com')
result = link_family_students_to_parent(parent)
print(result)  # Affiche le diagnostic
```

📖 [EXAMPLES](./EXAMPLES_PARENT_CARDS.md) - Scénario 7

---

## 🔧 Outils Disponibles

### Scripts Interactifs

```bash
./sync_parents.sh           # Menu interactif
./sync_parents.sh sync      # Synchronisation rapide
./sync_parents.sh test      # Tests et diagnostics
./sync_parents.sh verify    # Vérification de l'état
./sync_parents.sh help      # Aide complète
```

### Scripts Python

```bash
python manage.py shell < sync_family_cards.py      # Synchronisation
python manage.py shell < test_link_cards.py        # Tests
python manage.py shell < batch_link_all_parents.py # Liaison massive
```

### Fonctions Python

```python
from organizations.utils import (
    link_student_card_to_parent,      # Lier un parent-enfant
    link_family_students_to_parent,   # Lier toute une famille
    unlink_student_card_from_parent   # Supprimer un lien
)
```

---

## 📊 Architecture du Système

### Modèle de Données

```
Organization
    │
    ├── Family (Famille)
    │     ├── parents (M2M) → ParentProfile
    │     └── students (M2M) → StudentProfile
    │
    ├── ParentProfile
    │     └── card_accounts (M2M) → CardAccount  ⭐ Lien principal
    │
    ├── StudentProfile
    │     └── card_account (1:1) → CardAccount
    │
    └── CardAccount
          ├── student (1:1) → StudentProfile
          ├── parents (M2M) ← ParentProfile
          ├── recharges → CardRecharge
          └── purchases → CardPurchase
```

### Flux de Données

```
Famille "Dupont"
  ├── Parents: [Jean, Claire]
  └── Étudiants: [Marie, Paul]
        └── Cartes: [CLR001, CLR002]

Synchronisation ↓

Jean.card_accounts = [CLR001, CLR002]
Claire.card_accounts = [CLR001, CLR002]
```

📖 [SUMMARY](./PARENT_CARDS_SUMMARY.md) - Architecture complète

---

## 🎨 Interface Parent (Frontend)

### Dashboard Parent
**URL** : `/organizations/parent/dashboard/`

**Fonctionnalités** :
- ✅ Vue d'ensemble (solde total, nombre de cartes, enfants)
- ✅ Liste cliquable des comptes enfants
- ✅ Dernières recharges (5)
- ✅ Derniers achats (5)

### Transactions d'un Enfant
**URL** : `/organizations/parent/child/<id>/transactions/`

**Fonctionnalités** :
- ✅ Liste complète des transactions
- ✅ Détails : Date, Heure, Articles, Prix
- ✅ Informations carte (solde, statut)

### Rechargement (En développement)
**URL** : `/cards/card-recharge/parent/select-child/`

**Fonctionnalités** :
- ✅ Sélection visuelle des enfants
- 🔜 Paiement Mixx by YAS (T-Money)
- 🔜 Paiement Flooz (Moov Money)
- 🔜 Paiement Coris Money
- 🔜 Carte bancaire (Visa/Mastercard)

---

## 🔐 Sécurité

### Vérifications Automatiques

✅ **Vue** : Vérifie que le parent a le droit d'accéder aux données de l'enfant
✅ **Liaison** : Évite les doublons automatiquement
✅ **Synchronisation** : Idempotente (peut être exécutée plusieurs fois sans danger)

### Permissions

- **Parent** : Peut uniquement voir les cartes de SES enfants
- **Admin** : Peut tout voir et gérer toutes les liaisons
- **Staff** : Selon permissions configurées

---

## 📈 Statistiques et Rapports

### Vérification Rapide

```bash
./sync_parents.sh verify
```

**Affiche** :
- Nombre de familles, parents, étudiants, cartes
- Parents avec/sans cartes
- Étudiants sans carte
- Alertes et recommandations

### Rapport Détaillé

```python
# Générer un rapport CSV complet
python manage.py shell < scripts/generate_parent_report.py
```

📖 [EXAMPLES](./EXAMPLES_PARENT_CARDS.md) - Scénario 8

---

## 🆘 Résolution de Problèmes

### Problème : "Aucune famille trouvée"

**Cause** : Base de données vide

**Solution** : Créer des familles et importer les données

📖 [SYNC_GUIDE](./SYNC_FAMILY_CARDS_GUIDE.md) - Résolution de problèmes

---

### Problème : "Étudiant sans carte"

**Cause** : Card account non créé pour l'étudiant

**Solution** :
```python
from cards.models import CardAccount
from organizations.models import StudentProfile

student = StudentProfile.objects.get(email='student@email.com')
card = CardAccount.objects.create(
    organization=student.organization,
    card_number='CLR0099999',
    holder_type='student',
    holder_first_name=student.first_name,
    holder_last_name=student.last_name,
    status='active'
)
student.card_account = card
student.save()
```

📖 [SYNC_GUIDE](./SYNC_FAMILY_CARDS_GUIDE.md) - Résolution de problèmes

---

### Problème : "Parent ne voit pas les cartes"

**Cause** : Liaison manquante ou parent pas dans la famille

**Solution** :
```bash
./sync_parents.sh sync
```

📖 [EXAMPLES](./EXAMPLES_PARENT_CARDS.md) - Scénario 7

---

## ✅ Checklist de Déploiement

### Avant la Rentrée

- [ ] Importer toutes les familles
- [ ] Créer tous les profils parents
- [ ] Créer tous les profils étudiants
- [ ] Générer toutes les cartes (CardAccount)
- [ ] Lier cartes aux étudiants
- [ ] Exécuter synchronisation : `./sync_parents.sh sync`
- [ ] Vérifier : `./sync_parents.sh verify`
- [ ] Tester connexion parents (sample de 5-10 parents)
- [ ] Vérifier accès aux transactions
- [ ] Documentation lue par l'équipe technique

### Maintenance Hebdomadaire

- [ ] Vérifier nouveaux parents/étudiants
- [ ] Re-synchroniser : `./sync_parents.sh sync`
- [ ] Vérifier rapports d'erreurs
- [ ] Traiter les signalements parents

---

## 🎓 Formation

### Pour les Administrateurs

**Durée** : 1 heure

1. Lire [QUICK_START](./QUICK_START_PARENT_CARDS.md) (15 min)
2. Lire [EXAMPLES](./EXAMPLES_PARENT_CARDS.md) (30 min)
3. Pratiquer dans environnement de test (15 min)

### Pour le Support Technique

**Durée** : 2 heures

1. Lire [LINK_CARDS](./LINK_PARENT_STUDENT_CARDS.md) (1h)
2. Lire [SYNC_GUIDE](./SYNC_FAMILY_CARDS_GUIDE.md) (30 min)
3. Scénarios de résolution de problèmes (30 min)

### Pour les Développeurs

**Durée** : 3 heures

1. Lire [SUMMARY](./PARENT_CARDS_SUMMARY.md) (1h)
2. Étudier code source `organizations/utils.py` (1h)
3. Étudier vues et templates (1h)

---

## 🔄 Workflow Recommandé

### Import Initial

```
1. Préparer données (CSV)
    ↓
2. Importer familles, parents, étudiants
    ↓
3. Générer cartes pour étudiants
    ↓
4. Synchroniser : ./sync_parents.sh sync
    ↓
5. Vérifier : ./sync_parents.sh verify
    ↓
6. ✅ Prêt pour production
```

### Ajout Régulier

```
Nouveaux étudiants/parents
    ↓
./sync_parents.sh sync
    ↓
./sync_parents.sh verify
    ↓
✅ Synchronisé
```

---

## 📞 Support

### Documentation

📖 **Index complet** : [INDEX_PARENT_CARDS.md](./INDEX_PARENT_CARDS.md)

### Aide Interactive

```bash
./sync_parents.sh help
```

### Contact

Pour questions techniques : Consulter d'abord la documentation
Pour bugs : Créer une issue GitHub avec logs détaillés

---

## 🎉 Succès !

Si vous lisez ceci, vous êtes prêt à gérer le système parent-carte !

**Prochaine étape** : Exécuter votre première synchronisation

```bash
./sync_parents.sh sync
```

**Bonne chance !** 🚀

---

**Version** : 1.0
**Dernière mise à jour** : 2026-03-20
**Auteur** : Système Cafête
**License** : [À définir]
