# Menu Parent - Documentation

## 📋 Vue d'ensemble

Une vue simplifiée du menu de la cafétéria a été créée spécifiquement pour les parents. Cette vue affiche uniquement la liste des produits disponibles avec leurs prix, permettant aux parents de consulter facilement ce que leurs enfants peuvent acheter.

## ✨ Fonctionnalités

### 1. **Vue simplifiée du menu**
- ✅ Affichage des produits organisés par catégorie et sous-catégorie
- ✅ Prix clairement affichés en XOF
- ✅ Images des produits (si disponibles)
- ✅ Marques et codes produits
- ✅ Interface épurée et facile à consulter

### 2. **Organisation des produits**
```
Catégorie (ex: Boissons)
├── Sous-catégorie (ex: Boissons chaudes)
│   ├── Produit 1 + Prix
│   ├── Produit 2 + Prix
│   └── Produit 3 + Prix
├── Sous-catégorie (ex: Boissons froides)
│   ├── Produit 4 + Prix
│   └── Produit 5 + Prix
```

### 3. **Accès rapide**
- Menu accessible depuis la sidebar des parents
- Icône : 🍴 (utensils)
- Active class : `products_menu_page`

## 🎨 Interface utilisateur

### Éléments visuels

1. **Header de catégorie** : Fond dégradé lime-accent
2. **Cards produits** : Grille responsive (1/2/3 colonnes)
3. **Prix** : Texte en gras lime-accent
4. **Images** : Placeholder élégant si pas d'image
5. **Note d'information** : Bandeau bleu en bas de page

### Responsive Design

| Écran | Colonnes |
|-------|----------|
| Mobile (< 768px) | 1 colonne |
| Tablette (768-1024px) | 2 colonnes |
| Desktop (> 1024px) | 3 colonnes |

## 🔧 Fichiers créés/modifiés

### **Nouveaux fichiers**

1. **`stores/templates/store/parent_menu.html`**
   - Template pour afficher le menu parent
   - Responsive et accessible
   - Design cohérent avec l'application

### **Fichiers modifiés**

2. **`stores/views.py`**
   - Ajout de la fonction `products_menu()`
   - Récupère tous les produits actifs
   - Organise par catégorie et sous-catégorie

3. **`stores/urls.py`**
   - Ajout de la route `products-menu/`
   - URL name : `stores:products-menu`

4. **`cafette/config/sidebar.py`**
   - Modification du lien "Menu" pour les parents
   - Pointe vers `stores:products-menu` au lieu de `stores:product-list`

## 📊 Fonctionnement

### Flux de données

```
Parent clique "Menu"
    ↓
stores:products-menu (URL)
    ↓
products_menu() (Vue)
    ↓
Product.objects.filter(is_active=True) (Requête DB)
    ↓
Organisation par catégorie/sous-catégorie
    ↓
Rendu du template parent_menu.html
    ↓
Affichage des produits avec prix
```

### Requête optimisée

```python
products = Product.objects.filter(
    is_active=True
).select_related(
    'subcategory__category'  # Évite N+1 queries
).order_by(
    'subcategory__category__name',
    'subcategory__name',
    'name'
)
```

## 🧪 Tests

### Test 1 : Accès au menu
1. Se connecter en tant que parent
2. Cliquer sur "Menu" dans la sidebar
3. ✅ Vérifier : Page s'affiche avec titre "Menu de la cafétéria"

### Test 2 : Affichage des produits
1. Vérifier que les produits sont organisés par catégorie
2. ✅ Vérifier : Chaque produit affiche son prix en XOF
3. ✅ Vérifier : Les images s'affichent correctement (ou placeholder)

### Test 3 : Responsive
1. Réduire la fenêtre du navigateur
2. ✅ Vérifier : La grille passe de 3 à 2 à 1 colonne
3. ✅ Vérifier : Tous les éléments restent lisibles

### Test 4 : Aucun produit
1. Désactiver tous les produits
2. Recharger la page menu
3. ✅ Vérifier : Message "Aucun produit disponible" s'affiche

## 🎯 Cas d'usage

### Scénario 1 : Parent vérifie les prix
```
Parent : "Combien coûte un sandwich ?"
→ Clique sur Menu
→ Navigue à Catégorie > Sandwiches
→ Voit : Sandwich Jambon-Fromage - 500 XOF
```

### Scénario 2 : Parent planifie le budget
```
Parent : "Mon enfant veut 2000 XOF pour la semaine"
→ Consulte le menu
→ Calcule : 5 jours × 400 XOF = 2000 XOF
→ Décide du budget hebdomadaire
```

### Scénario 3 : Parent vérifie la disponibilité
```
Parent : "Mon enfant peut-il acheter des fruits ?"
→ Consulte le menu
→ Voit la catégorie "Fruits"
→ Constate : Pommes, Bananes disponibles
```

## 🔐 Sécurité

### Contrôle d'accès
- ✅ Seuls les utilisateurs authentifiés peuvent accéder
- ✅ Affiche uniquement les produits actifs
- ✅ Filtrage par organisation (via TenantManager)

### Permissions
- Aucune permission spéciale requise
- Accessible à tous les parents authentifiés
- Lecture seule (aucune modification possible)

## 📱 Interface mobile

### Optimisations
- ✅ Grille responsive (1 colonne sur mobile)
- ✅ Images optimisées avec `max-h-32`
- ✅ Texte `line-clamp-2` pour noms longs
- ✅ Touch-friendly (padding généreux)

### Performance
- Lazy loading des images (navigateur)
- Requêtes optimisées avec `select_related`
- Pas de JavaScript requis

## 🚀 Évolutions futures possibles

### Court terme
- [ ] Filtrage par catégorie (dropdown)
- [ ] Recherche de produits
- [ ] Indicateur de disponibilité en stock

### Moyen terme
- [ ] Historique des prix
- [ ] Produits favoris du parent
- [ ] Notifications nouveaux produits

### Long terme
- [ ] Suggestions basées sur les achats de l'enfant
- [ ] Comparaison de prix
- [ ] Informations nutritionnelles

## 💡 Différences avec la vue admin

| Fonctionnalité | Vue Parent | Vue Admin |
|----------------|------------|-----------|
| Affichage | Liste simple | Table avec actions |
| Informations | Prix, nom, image | Tous les champs |
| Actions | Aucune | CRUD complet |
| Stock | Non affiché | Affiché |
| Catégories | Groupement visuel | Filtres |
| Recherche | Non | Oui |
| Tri | Alphabétique fixe | Personnalisable |

## 📝 Notes importantes

1. **Seuls les produits actifs** (`is_active=True`) sont affichés
2. **Organisation automatique** par catégorie et sous-catégorie
3. **Prix en XOF** uniquement (pas de conversion)
4. **Images optionnelles** avec fallback élégant
5. **Performance optimisée** via `select_related()`

## 🎓 Code exemple

### Accès à la vue
```python
# URL
/stores/products-menu/

# Template
{% url 'stores:products-menu' %}
```

### Template snippet
```html
<!-- Afficher le prix d'un produit -->
<span class="text-xl font-bold text-lime-accent">
  {{ product.price|floatformat:0 }} XOF
</span>
```

### Vue snippet
```python
# Récupérer les produits
products = Product.objects.filter(
    is_active=True
).select_related('subcategory__category')
```

---

**La vue menu parent est maintenant opérationnelle !** 🎉

Les parents peuvent :
- ✅ Consulter tous les produits disponibles
- ✅ Voir les prix clairement affichés
- ✅ Planifier le budget de leur enfant
- ✅ Accéder facilement depuis la sidebar
