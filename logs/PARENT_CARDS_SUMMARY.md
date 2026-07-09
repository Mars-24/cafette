# Résumé : Système de Liaison Parent-Carte Enfant

## 📋 Vue d'ensemble

Système complet pour gérer les liens entre les comptes de cartes des étudiants et leurs parents, permettant aux parents de :
- ✅ Consulter les transactions de leurs enfants
- ✅ Recharger les cartes de leurs enfants
- ✅ Voir les soldes en temps réel
- ✅ Accéder au menu de la cantine

## 🎯 Fonctionnalités implémentées

### 1. Interface Parents (Templates)

#### Dashboard Parent
**Fichier** : `organizations/templates/organization/parent/dashboard.html`

**Fonctionnalités** :
- Affichage des cartes récapitulatives (Total Cards, Total Balance, Children)
- Liens d'ancre vers la section "Card Accounts"
- Liste cliquable des comptes de cartes des enfants
- Dernières recharges (5 plus récentes)
- Derniers achats (5 plus récents)

#### Page Transactions par Enfant
**Fichier** : `organizations/templates/organization/parent/child_transactions.html`

**Fonctionnalités** :
- Vue détaillée de toutes les transactions d'un enfant
- Affichage : Date/Heure, Articles achetés, Prix
- Informations sur la carte (titulaire, solde, nombre de transactions)
- Bouton retour vers le dashboard

### 2. Backend (Vues et URLs)

#### Vue : `parent_child_transactions`
**Fichier** : `organizations/views.py:154-205`

**Sécurité** :
- Vérifie que l'utilisateur est bien un parent
- Vérifie que le compte appartient à un de ses enfants
- Récupère toutes les transactions (CardPurchase)

**URL** : `/organizations/parent/child/<uuid:card_account_id>/transactions/`

### 3. Système de Synchronisation

#### Script Automatique : `sync_family_cards.py`

**Fonction** : Synchronise automatiquement les familles → parents → card_accounts

**Processus** :
1. Parcourt toutes les familles
2. Pour chaque famille, récupère parents et étudiants
3. Lie les card_accounts des étudiants à chaque parent
4. Évite les doublons
5. Génère un rapport détaillé

**Usage** :
```bash
python manage.py shell < sync_family_cards.py
```

**Statistiques fournies** :
- Familles traitées
- Parents mis à jour
- Cartes liées (nouvelles + existantes)
- Étudiants sans carte

### 4. Fonctions Utilitaires

**Fichier** : `organizations/utils.py`

#### `link_student_card_to_parent(parent, student, verbose=True)`
Lie la carte d'un étudiant individuel à un parent.

```python
from organizations.utils import link_student_card_to_parent
link_student_card_to_parent(parent, student)
```

#### `link_family_students_to_parent(parent, family=None, verbose=True)`
Lie toutes les cartes des étudiants d'une ou plusieurs familles.

```python
from organizations.utils import link_family_students_to_parent
link_family_students_to_parent(parent)  # Toutes les familles du parent
```

#### `unlink_student_card_from_parent(parent, student, verbose=True)`
Supprime le lien entre une carte et un parent.

```python
from organizations.utils import unlink_student_card_from_parent
unlink_student_card_from_parent(parent, student)
```

### 5. Interface de Rechargement Mobile

**Fichier** : `cards/templates/card_recharge/recharge_as_parent.html`

**Fonctionnalités** :
- Sélection visuelle des enfants
- Popup "Coming Soon" pour les moyens de paiement
- Support prévu pour : Mixx by YAS, Flooz, Coris Money, Carte Bancaire
- Animation fluide et design moderne

### 6. Corrections et Améliorations

#### Remplacement XOF → FCFA
**Fichiers modifiés** :
- `stores/templates/store/parent_menu.html`
- `cards/templates/card_account/detail.html`
- `organizations/templates/organization/detail.html`
- `organizations/models.py`
- `cards/views.py`
- `cards/services/semoa.py`

**Migration** : `organizations/migrations/0023_change_currency_xof_to_fcfa.py`
- Met à jour toutes les organisations existantes

## 📚 Documentation

### Guides principaux

1. **[QUICK_START_PARENT_CARDS.md](./QUICK_START_PARENT_CARDS.md)**
   - Démarrage rapide
   - Exemples simples
   - 2 méthodes de liaison

2. **[LINK_PARENT_STUDENT_CARDS.md](./LINK_PARENT_STUDENT_CARDS.md)**
   - Documentation complète des fonctions
   - Exemples détaillés
   - Résolution de problèmes
   - Scripts avancés

3. **[SYNC_FAMILY_CARDS_GUIDE.md](./SYNC_FAMILY_CARDS_GUIDE.md)**
   - Guide du script de synchronisation
   - Exemples de sortie
   - Vérifications manuelles
   - Cas particuliers

### Scripts de test

1. **[test_link_cards.py](./test_link_cards.py)**
   - Vérifie que les fonctions sont opérationnelles
   - Affiche les statistiques
   - Fournit des exemples d'utilisation

2. **[batch_link_all_parents.py](./batch_link_all_parents.py)**
   - Liaison en masse de tous les parents
   - Mode DRY_RUN pour simulation
   - Rapport détaillé avec confirmation

## 🔄 Workflow Recommandé

### Configuration Initiale

1. **Importer les données**
   - Créer les organisations
   - Importer les familles
   - Importer les parents et étudiants
   - Créer les card_accounts pour les étudiants

2. **Synchroniser les liaisons**
   ```bash
   python manage.py shell < sync_family_cards.py
   ```

3. **Vérifier**
   ```bash
   python manage.py shell < test_link_cards.py
   ```

### Maintenance Régulière

- **Après ajout de nouveaux étudiants** : Re-exécuter `sync_family_cards.py`
- **Après création de nouvelles familles** : Re-exécuter `sync_family_cards.py`
- **Après assignation de nouveaux parents** : Re-exécuter `sync_family_cards.py`

### Liaisons Manuelles (cas particuliers)

```python
# Dans le shell Django
from organizations.utils import link_student_card_to_parent
from organizations.models import ParentProfile, StudentProfile

parent = ParentProfile.objects.get(email='parent@example.com')
student = StudentProfile.objects.get(email='student@example.com')
link_student_card_to_parent(parent, student)
```

## 🎨 Expérience Utilisateur Parent

### Connexion Parent

1. Parent se connecte avec ses identifiants
2. Redirigé vers `/organizations/parent/dashboard/`

### Dashboard

- Voir les 3 cartes récapitulatives (cliquables)
- Consulter la liste des cartes des enfants
- Voir les dernières recharges
- Voir les derniers achats

### Consulter les Transactions d'un Enfant

1. Cliquer sur une ligne dans "Card Accounts"
2. Redirection vers `/organizations/parent/child/<id>/transactions/`
3. Vue complète de toutes les transactions avec détails

### Recharger une Carte (à venir)

1. Cliquer sur "Recharge" dans le dashboard
2. Sélectionner l'enfant
3. Sélectionner le moyen de paiement
4. Popup "Coming Soon" (fonctionnalité en développement)

## 📊 Modèle de Données

### Relations

```
Organization
  ├── Family (1..*)
  │     ├── ParentProfile (M2M)
  │     └── StudentProfile (M2M)
  │
  ├── ParentProfile (1..*)
  │     └── card_accounts (M2M) → CardAccount
  │
  ├── StudentProfile (1..*)
  │     └── card_account (1:1) → CardAccount
  │
  └── CardAccount (1..*)
        ├── student (1:1) → StudentProfile
        ├── parents (M2M) ← ParentProfile
        ├── recharges (1..*) → CardRecharge
        └── purchases (1..*) → CardPurchase (via Sale)
```

### Champ Clé : `ParentProfile.card_accounts`

```python
class ParentProfile(OrganizationScopedModel, ActivatableModel):
    # ...
    card_accounts = models.ManyToManyField(
        "cards.CardAccount",
        blank=True,
        related_name="parents",
        verbose_name=_("Linked student cards")
    )
```

**Avantage** :
- Un parent peut voir plusieurs enfants
- Un enfant (carte) peut avoir plusieurs parents
- Flexibilité totale pour gérer les familles recomposées

## ✅ Tests et Validation

### Test de Base
```bash
python manage.py shell < test_link_cards.py
```

### Test de Synchronisation
```bash
python manage.py shell < sync_family_cards.py
```

### Vérification Manuelle
```python
from organizations.models import ParentProfile

parent = ParentProfile.objects.first()
print(f"Parent: {parent.full_name}")
print(f"Cartes: {parent.card_accounts.count()}")

for card in parent.card_accounts.all():
    print(f"  - {card.card_number}: {card.holder_first_name}")
```

## 🚀 Prochaines Étapes

### Fonctionnalités en Développement

1. **Paiement Mobile**
   - Intégration Mixx by YAS (T-Money)
   - Intégration Flooz (Moov Money)
   - Intégration Coris Money
   - Paiement par carte bancaire

2. **Notifications**
   - Notification lors des achats
   - Alerte de solde faible
   - Confirmation de recharge

3. **Statistiques Parent**
   - Graphiques de dépenses
   - Historique des recharges
   - Rapport mensuel

4. **Contrôle Parental**
   - Limites de dépenses journalières
   - Restrictions sur certains produits
   - Blocage temporaire de carte

## 🆘 Support

### En cas de problème

1. Consulter [LINK_PARENT_STUDENT_CARDS.md](./LINK_PARENT_STUDENT_CARDS.md) - Section "Résolution de problèmes"
2. Consulter [SYNC_FAMILY_CARDS_GUIDE.md](./SYNC_FAMILY_CARDS_GUIDE.md) - Section "🚨 Résolution de problèmes"
3. Exécuter les scripts de test pour diagnostiquer

### Commandes Utiles

```bash
# Vérifier les familles
python manage.py shell
>>> from organizations.models import Family
>>> Family.objects.count()

# Vérifier les parents avec cartes
>>> from organizations.models import ParentProfile
>>> from django.db.models import Count
>>> ParentProfile.objects.annotate(c=Count('card_accounts')).filter(c__gt=0).count()

# Vérifier les étudiants avec cartes
>>> from organizations.models import StudentProfile
>>> StudentProfile.objects.exclude(card_account__isnull=True).count()
```

## 📝 Notes Importantes

1. **Sécurité** : Les vues vérifient toujours que le parent a le droit d'accéder aux informations de l'enfant
2. **Performance** : Utilisation de `select_related` et `prefetch_related` pour optimiser les requêtes
3. **Idempotence** : Tous les scripts peuvent être exécutés plusieurs fois sans créer de doublons
4. **Validation** : Vérifications systématiques avant chaque liaison
5. **Traçabilité** : Logs détaillés et rapports complets

---

**Version** : 1.0
**Date** : 2026-03-20
**Auteur** : System Cafête
