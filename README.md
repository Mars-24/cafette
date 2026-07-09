# Cafête

**La Cafête** est un système de gestion de cantine scolaire conçu pour faciliter l’administration, la communication et le suivi des services de restauration entre les établissements, le personnel, les parents (ou tuteurs) et les élèves.

---

## Présentation

Cafête offre une solution centralisée pour gérer efficacement les opérations liées à la cantine : gestion des repas, des utilisateurs, des paiements, et de la communication. La plateforme vise à améliorer la transparence, réduire la charge administrative et garantir une meilleure expérience pour tous les acteurs impliqués dans l’écosystème scolaire.

---

## Fonctionnalités

### Rôles utilisateurs & permissions

* Administrateurs de l’établissement
* Personnel de la cantine
* Personnel enseignant et non enseignant
* Parents / Tuteurs
* Élèves

---

### Gestion de la cantine

* Gestion de plusieurs établissements ou campus
* Attribution des élèves et du personnel à une cantine
* Gestion des informations de l’établissement (logo, devise, coordonnées)

---

### Gestion des repas

* Création et planification des menus
* Suivi des repas journaliers
* Gestion des régimes alimentaires et restrictions (allergies, préférences)
* Historique de consommation par élève

---

### Gestion des paiements & abonnements

* Suivi des abonnements à la cantine
* Gestion des paiements (mensuels, hebdomadaires ou par repas)
* Statut des paiements (payé, en attente, en retard)
* Génération de rapports financiers

---

### Tableau de bord dynamique

* Tableaux de bord personnalisés selon le rôle utilisateur
* Statistiquess clés (repas servis, paiements, fréquentation)
* Interface moderne, responsive et intuitive

---

### Communication & notifications

* Notifications entre la cantine, l’administration et les parents
* Alertes sur les menus, paiements ou changements importants
* Historique des messages

---

### Support multi-établissements

* Possibilité de gérer plusieurs cantines depuis un seul compte
* Les super-administrateurs peuvent accéder à tous les établissements
* Changement rapide de contexte entre établissements

---

## Technologies utilisées

* **Python & Django** (backend)
* **Django Templates** avec **Tailwind CSS** et **HTMX** (frontend)
* **FontAwesome** pour les icônes UI
* **PostgreSQL** (ou toute base de données compatible Django)
* Middleware personnalisé pour la gestion du contexte établissement (cantine active)

