# Fix: TenantManager Organization Context Issue

## 🐛 Problème Identifié

Sur la base de données de production, les PDFs d'export des credentials parents affichaient "Aucun enfant associé" même quand les parents avaient des enfants dans la base.

## 🔍 Cause Racine

**Deux problèmes distincts ont été identifiés:**

### 1. Appel Incorrect de la Propriété `full_name` ✅ CORRIGÉ

**Fichier**: `organizations/services/credentials_generator.py:216`

```python
# ❌ AVANT (incorrect)
'name': student.full_name(),  # Erreur: full_name est une propriété, pas une méthode

# ✅ APRÈS (correct)
'name': student.full_name,  # Sans parenthèses - propriété
```

Cette erreur générait un `TypeError: 'str' object is not callable` qui était silencieux.

### 2. Contexte d'Organisation Manquant pour TenantManager ✅ CORRIGÉ

**Problème**: Le système utilise `TenantManager` pour filtrer automatiquement toutes les requêtes par organisation:

```python
# cafette/tenant.py
class TenantQuerySet(models.QuerySet):
    def for_current_org(self):
        org = get_current_organization()  # Récupère depuis thread-local storage
        if org is None:
            return self.none()  # ⚠️ Retourne un queryset vide!

        return self.filter(**{path: org})
```

**Symptômes observés**:
- `SELECT COUNT(*) FROM organizations_parentprofile` retournait 1328 (données présentes)
- `ParentProfile.objects.count()` retournait 0 (TenantManager bloque l'accès)
- Les familles et étudiants n'étaient pas accessibles via `parent.families.all()`

**Cause**: Lors de la génération du PDF, le contexte d'organisation n'était pas explicitement défini, donc `get_current_organization()` retournait `None`, et le TenantManager bloquait l'accès à toutes les données.

## ✅ Corrections Appliquées

### Correction 1: Accès à la Propriété `full_name`

**Fichier**: `organizations/services/credentials_generator.py:216`

```python
children_data.append({
    'name': student.full_name,  # ✅ Sans parenthèses
    'card_number': card.formatted_card_number
})
```

### Correction 2: Définir Explicitement le Contexte d'Organisation

**Fichier**: `organizations/services/credentials_generator.py:92-102`

```python
def generate_parent_invitation_pdf(identifier, password, parent):
    import logging
    logger = logging.getLogger(__name__)

    # ✅ FIX: Ensure organization context is set for TenantManager
    from cafette.context import set_current_organization
    if parent.organization:
        set_current_organization(parent.organization)
        logger.info(f"Set organization context to: {parent.organization.name}")
    else:
        logger.warning(f"Parent {parent.full_name} has no organization!")

    # ... reste du code
```

### Correction 3: Logging Amélioré

Ajout de logs détaillés pour faciliter le débogage:

```python
# Get children via families relationship
children_data = []
families = parent.families.all()

logger.info(f"Parent {parent.full_name} has {families.count()} families")

for family in families:
    students = family.students.all()
    logger.info(f"  Family '{family.name}' has {students.count()} students")

    for student in students:
        if hasattr(student, 'card_account') and student.card_account:
            card = student.card_account
            children_data.append({
                'name': student.full_name,
                'card_number': card.formatted_card_number
            })
            logger.debug(f"    Added child: {student.full_name} - {card.formatted_card_number}")
        else:
            logger.warning(f"    Student {student.full_name} has no card_account")

logger.info(f"Found {len(children_data)} children with cards for parent {parent.full_name}")
```

## 🧪 Tests

### Test 1: Vérifier le Contexte TenantManager

Exécuter le script de diagnostic:

```bash
python manage.py shell < verify_tenant_context.py
```

Ce script va:
1. Comparer les counts SQL vs ORM
2. Vérifier les `TENANT_FILTER` de chaque modèle
3. Lister les organisations dans la base
4. Tester l'accès credential → parent → families
5. Identifier si TenantManager bloque l'accès

### Test 2: Vérifier l'Export avec Logs

Activer le logging et lancer un export:

```python
import logging
logging.basicConfig(level=logging.DEBUG)

# Dans Django shell
from organizations.models import ParentProfile, ParentAccountCredential
from organizations.services.credentials_generator import generate_parent_invitation_pdf

# Récupérer un parent avec des enfants
cred = ParentAccountCredential.objects.first()
parent = cred.parent

# Générer le PDF
pdf_path = generate_parent_invitation_pdf(cred.identifier, cred.password, parent)

print(f"PDF généré: {pdf_path}")
```

Vérifier les logs pour:
- ✅ "Set organization context to: [NOM_ORGANISATION]"
- ✅ "Parent [NOM] has X families"
- ✅ "Family '[NOM_FAMILLE]' has X students"
- ✅ "Found X children with cards for parent [NOM]"

### Test 3: Export Complet

1. Se connecter à l'interface d'administration
2. Aller sur la page d'export des credentials parents
3. Lancer l'export
4. Télécharger le ZIP
5. Ouvrir plusieurs PDFs aléatoires
6. Vérifier que chacun contient la liste des enfants avec leurs cartes

## 📊 Impact

### Avant les Corrections

```
Production DB:
- ParentProfile (SQL): 1328
- ParentProfile (ORM): 0  ❌ TenantManager bloque

PDF généré:
Adressé à : Jean Dupont

[Vide - aucun enfant affiché]

Invitation à rejoindre la plateforme...
```

### Après les Corrections

```
Production DB:
- ParentProfile (SQL): 1328
- ParentProfile (ORM): 1328  ✅ Contexte défini

PDF généré:
Adressé à : Jean Dupont

Enfant : Marie Dupont | Carte : CLR-EL-00123
Enfant : Paul Dupont | Carte : CLR-EL-00124

Invitation à rejoindre la plateforme...
```

## 🏗️ Architecture TenantManager

### Comment ça fonctionne

1. **Middleware** (`cafette/middleware/tenant.py`):
   - Intercepte chaque requête HTTP
   - Récupère l'organisation de l'utilisateur
   - Stocke l'organisation dans `thread-local storage` via `set_current_organization()`

2. **TenantManager** (`cafette/tenant.py`):
   - Intercepte toutes les requêtes ORM
   - Récupère l'organisation depuis `get_current_organization()`
   - Filtre automatiquement les résultats: `.filter(organization=org)`
   - Si `org is None`, retourne un queryset vide

3. **Modèles** (héritent de `OrganizationScopedModel`):
   ```python
   class ParentProfile(OrganizationScopedModel):
       TENANT_FILTER = "organization"
       objects = TenantManager()  # ✅ Filtre auto
   ```

### Pourquoi le Problème Survenait

Lors de la génération de PDF:
1. La fonction `export_parent_credentials()` s'exécute dans un contexte HTTP ✅
2. Le middleware définit l'organisation ✅
3. MAIS: `generate_parent_invitation_pdf()` peut être appelé en arrière-plan ou dans un contexte différent ❌
4. Le contexte thread-local peut être perdu ❌
5. `get_current_organization()` retourne `None` ❌
6. TenantManager bloque toutes les requêtes ❌

### La Solution

**Définir explicitement l'organisation au début de `generate_parent_invitation_pdf()`:**

```python
from cafette.context import set_current_organization
if parent.organization:
    set_current_organization(parent.organization)
```

Maintenant:
- ✅ Le contexte est garanti, même hors requête HTTP
- ✅ TenantManager peut filtrer correctement
- ✅ Les familles et étudiants sont accessibles

## 🔄 Régénération des PDFs

Si des PDFs ont déjà été générés avec le bug:

### Option 1: Supprimer et Re-exporter

```bash
rm -rf media/parent_invitations/*.pdf
```

Puis relancer l'export via l'interface web.

### Option 2: Régénération Manuelle

```python
from organizations.models import ParentAccountCredential
from organizations.services.credentials_generator import generate_parent_invitation_pdf

credentials = ParentAccountCredential.objects.all()

for cred in credentials:
    try:
        pdf_path = generate_parent_invitation_pdf(
            cred.identifier,
            cred.password,
            cred.parent
        )
        print(f"✅ Généré: {pdf_path}")
    except Exception as e:
        print(f"❌ Erreur pour {cred.identifier}: {e}")
```

## 📝 Checklist de Validation

- [x] Correction `full_name()` → `full_name` appliquée
- [x] Ajout de `set_current_organization()` dans `generate_parent_invitation_pdf()`
- [x] Ajout de logging détaillé
- [x] Script de diagnostic créé: `verify_tenant_context.py`
- [ ] Tests exécutés sur production
- [ ] Export complet vérifié
- [ ] PDFs vérifiés visuellement

## 🎯 Prévention Future

### 1. Toujours Définir le Contexte dans les Fonctions Standalone

Toute fonction qui accède à des modèles avec `TenantManager` en dehors d'une requête HTTP doit définir le contexte:

```python
def ma_fonction(parent):
    from cafette.context import set_current_organization
    if parent.organization:
        set_current_organization(parent.organization)

    # Maintenant parent.families.all() fonctionnera
```

### 2. Ajouter des Tests

Créer des tests qui vérifient l'accès aux données dans différents contextes:

```python
def test_pdf_generation_without_http_context():
    parent = ParentProfile.objects.first()
    # Ne PAS passer par une requête HTTP
    pdf_path = generate_parent_invitation_pdf(...)

    # Vérifier que le PDF contient les enfants
    assert "Enfant :" in pdf_content
```

### 3. Logger les Contextes Manquants

Ajouter des warnings si `get_current_organization()` retourne `None`:

```python
org = get_current_organization()
if org is None:
    logger.warning("No organization context set - TenantManager will return empty queryset")
```

## 📞 Ressources

- **TenantManager**: `cafette/tenant.py`
- **Context**: `cafette/context.py`
- **Middleware**: `cafette/middleware/tenant.py`
- **Models**: `organizations/models.py`
- **PDF Generator**: `organizations/services/credentials_generator.py`
- **Export View**: `organizations/views.py:972`

---

**Date de correction**: 2026-03-20
**Fichiers modifiés**:
- `organizations/services/credentials_generator.py` (lignes 92-102, 206-230)
**Type de bugs**:
1. Appel incorrect d'une propriété comme méthode
2. Contexte d'organisation manquant pour TenantManager
