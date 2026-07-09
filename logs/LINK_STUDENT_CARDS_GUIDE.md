# Guide: Associer les CardAccount aux StudentProfile

## 🎯 Objectif

Résoudre le problème où les étudiants n'ont pas de `card_account` associé, ce qui empêche leurs informations d'apparaître dans les exports parents.

## 🐛 Symptômes

Dans les logs de génération de PDF:
```
Student BEBEI Essoninam Godwin has no card_account
Student TOSSOU Yao Emmanuel has no card_account
Student TOSSOU Komi David has no card_account
```

Dans les PDFs parents:
```
Adressé à : Parent XYZ

[Aucun enfant - car students n'ont pas de card_account]
```

## 🔍 Diagnostic

### Vérifier la Situation

```bash
python manage.py shell < check_student_cards.py
```

Ce script affiche:
- ✅ Nombre d'étudiants avec carte
- ❌ Nombre d'étudiants sans carte
- ✅ Nombre de cartes avec étudiant lié
- ❌ Nombre de cartes sans étudiant lié
- 📋 Échantillons d'étudiants/cartes non liés

## 🔧 Solutions

### Solution 1: Lier les Cartes Existantes (Recommandé en premier)

Si des cartes existent déjà mais ne sont pas liées aux étudiants:

```bash
# Mode DRY RUN (test sans modification)
python manage.py shell < link_student_cards.py
```

**Stratégies de liaison:**

1. **Par user_id** (le plus fiable):
   - Cherche une carte avec le même `user_id` que l'étudiant
   - Garantit une correspondance exacte

2. **Par nom + email**:
   - Cherche une carte avec le même nom (first_name, last_name)
   - Affine avec l'email si disponible

3. **Par student_id**:
   - Si vous avez un champ personnalisé liant carte et student_id

**Pour appliquer les changements:**

1. Éditer `link_student_cards.py`
2. Changer `DRY_RUN = True` en `DRY_RUN = False`
3. Relancer: `python manage.py shell < link_student_cards.py`

### Solution 2: Créer de Nouvelles Cartes

Pour les étudiants qui n'ont vraiment pas de carte:

```bash
# Mode DRY RUN (test sans modification)
python manage.py shell < create_student_cards.py
```

**Ce que fait le script:**

1. Trouve tous les étudiants sans `card_account`
2. Vérifie que l'étudiant a une organisation
3. Génère un `card_number` unique: `{org.card_prefix}EL{serial:05d}`
   - Exemple: `CLREL00123`
4. Crée une `CardAccount` avec:
   - `holder_type = 'student'`
   - `holder_first_name`, `holder_last_name` depuis StudentProfile
   - `organization` depuis StudentProfile
   - `balance = 0`
   - `status = 'active'`
5. Lie la carte au StudentProfile

**Pour appliquer les changements:**

1. Éditer `create_student_cards.py`
2. Changer `DRY_RUN = True` en `DRY_RUN = False`
3. Relancer: `python manage.py shell < create_student_cards.py`

### Solution 3: Script Automatique Complet

Pour tout faire d'un coup:

```bash
./fix_student_cards.sh
```

Ce script exécute:
1. **Diagnostic** - Vérifier la situation
2. **Liaison** - Lier les cartes existantes
3. **Création** - Créer des cartes pour les étudiants restants

## 📊 Vérification Post-Fix

Après avoir appliqué les corrections:

```bash
# Vérifier que tous les étudiants ont maintenant une carte
python manage.py shell < check_student_cards.py
```

Résultat attendu:
```
✅ Étudiants avec card_account_id: 1234
❌ Étudiants sans card_account_id: 0

✅ Tous les étudiants ont une carte!
```

## 🧪 Test de Génération PDF

Après avoir lié les cartes, tester la génération de PDF:

```bash
python manage.py shell < test_option_a.py
```

Les logs devraient maintenant afficher:
```
✅ Set organization context to: École Primaire
✅ Parent Jean Dupont linked to 2 family IDs: [1, 2]
✅ Retrieved 2 families from IDs
✅   Family 'Famille Dupont' has 2 students
✅     Added child: Marie Dupont - CLR-EL-00123
✅     Added child: Paul Dupont - CLR-EL-00124
✅ Found 2 children with cards for parent Jean Dupont
```

Au lieu de:
```
❌ Student Marie Dupont has no card_account
❌ Student Paul Dupont has no card_account
```

## 🏗️ Architecture

### Modèle de Données

```
StudentProfile
├── card_account (OneToOneField → CardAccount)
├── organization (ForeignKey → Organization)
├── user (OneToOneField → CustomUser)
├── first_name
├── last_name
├── email
└── student_id

CardAccount
├── card_number (unique)
├── holder_type ('student', 'employee', 'parent')
├── holder_first_name
├── holder_last_name
├── organization (ForeignKey → Organization)
├── user (OneToOneField → CustomUser)
├── balance
└── status
```

### Relation

```
StudentProfile.card_account → CardAccount.id
CardAccount.student (reverse) → StudentProfile
```

## ⚠️ Précautions

### Avant de Créer des Cartes

1. **Vérifier les doublons**: Un étudiant ne doit avoir qu'UNE seule carte
2. **Vérifier l'organisation**: Chaque étudiant doit avoir une organisation valide
3. **Tester en DRY_RUN**: Toujours tester avec `DRY_RUN = True` d'abord

### Numéros de Carte

Le format de `card_number` dépend de l'organisation:
- `{org.card_prefix}EL{serial:05d}`
- Exemple: `CLREL00123`
  - `CLR` = card_prefix de l'organisation
  - `EL` = Élève (student)
  - `00123` = serial sur 5 chiffres

**Important**: Le script trouve automatiquement le prochain serial disponible.

## 🔄 Workflow Complet

### Étape 1: Diagnostic

```bash
python manage.py shell < check_student_cards.py
```

Analyser:
- Combien d'étudiants sans carte?
- Combien de cartes sans étudiant?
- Y a-t-il des cartes à lier?

### Étape 2: Liaison

Si des cartes existent:

```bash
# Test
python manage.py shell < link_student_cards.py

# Vérifier les résultats dans les logs
# Si OK, éditer et mettre DRY_RUN = False

# Appliquer
python manage.py shell < link_student_cards.py
```

### Étape 3: Création

Pour les étudiants toujours sans carte:

```bash
# Test
python manage.py shell < create_student_cards.py

# Vérifier les résultats dans les logs
# Si OK, éditer et mettre DRY_RUN = False

# Appliquer
python manage.py shell < create_student_cards.py
```

### Étape 4: Vérification

```bash
# Vérifier que tous les étudiants ont une carte
python manage.py shell < check_student_cards.py

# Tester la génération PDF
python manage.py shell < test_option_a.py
```

### Étape 5: Test en Production

1. Générer un PDF pour un parent
2. Vérifier que les enfants apparaissent avec leurs cartes
3. Lancer un export complet
4. Vérifier 3-5 PDFs aléatoires

## 📁 Fichiers

| Fichier | Description |
|---------|-------------|
| `check_student_cards.py` | Diagnostic de l'association |
| `link_student_cards.py` | Lier les cartes existantes |
| `create_student_cards.py` | Créer de nouvelles cartes |
| `fix_student_cards.sh` | Script automatique complet |
| `LINK_STUDENT_CARDS_GUIDE.md` | Ce guide |

## 🎯 Résultats Attendus

### Avant

```sql
SELECT COUNT(*) FROM organizations_studentprofile WHERE card_account_id IS NULL;
-- Résultat: 1234 (étudiants sans carte)
```

Logs PDF:
```
❌ Student BEBEI Essoninam Godwin has no card_account
❌ Student TOSSOU Yao Emmanuel has no card_account
```

### Après

```sql
SELECT COUNT(*) FROM organizations_studentprofile WHERE card_account_id IS NULL;
-- Résultat: 0 (tous les étudiants ont une carte)
```

Logs PDF:
```
✅ Added child: BEBEI Essoninam Godwin - CLR-EL-00789
✅ Added child: TOSSOU Yao Emmanuel - CLR-EL-00790
✅ Found 2 children with cards for parent TOSSOU
```

PDF Résultat:
```
Adressé à : TOSSOU (Parent)

Enfant : BEBEI Essoninam Godwin | Carte : CLR-EL-00789
Enfant : TOSSOU Yao Emmanuel | Carte : CLR-EL-00790
```

## 📞 Support

En cas de problème:

1. Vérifier les logs du script
2. Vérifier que l'étudiant a une organisation
3. Vérifier qu'il n'y a pas de carte en doublon
4. Vérifier que le card_number est unique

---

**Date**: 2026-03-20
**Objectif**: Associer CardAccount aux StudentProfile
**Impact**: Résout "has no card_account" dans les exports parents
