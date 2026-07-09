from __future__ import annotations

from datetime import date
from pathlib import Path

from docx import Document


def _h(doc: Document, text: str, level: int) -> None:
    doc.add_heading(text, level=level)


def _p(doc: Document, text: str) -> None:
    doc.add_paragraph(text)


def _b(doc: Document, items: list[str]) -> None:
    for item in items:
        doc.add_paragraph(item, style="List Bullet")


def build_doc_en() -> Document:
    doc = Document()

    doc.add_heading("La Cafête — User Guide (Training & Troubleshooting)", level=0)
    _p(doc, f"Generated: {date.today().isoformat()}")
    _p(
        doc,
        "This guide is generated from the current source code of the Cafête application. "
        "It describes what the app does today (not marketing/roadmap features).",
    )

    _h(doc, "1. What Cafête Is", 1)
    _p(
        doc,
        "Cafête is a school canteen / cafeteria operations system focused on card-based purchases, "
        "top-ups (recharges), inventory, and end-of-day cash closing. It supports multiple organizations "
        "(e.g., multiple schools/campuses) and role-based access.",
    )

    _h(doc, "2. Key Concepts (Plain Language)", 1)
    _b(
        doc,
        [
            "Organization: a school/campus/company that runs a canteen/store. Most data is separated by organization.",
            "Role: what a user is allowed to do (parent, cardholder, cashier, vendor, supervisor, admin).",
            "Card Account: a wallet tied to a person (student/employee) used to pay at the point of sale.",
            "Recharge (Top-up): adding money to a card (cash or mobile payment).",
            "Transaction Ledger: a history of debits/credits that also determines the card balance.",
            "Sale: a basket/checkout event at the POS (products + quantities + total).",
            "Inventory Movement: a stock entry/exit (sales automatically create exits).",
            "Cash Closing: counting cash at end of day and comparing with expected totals.",
        ],
    )

    _h(doc, "3. Who Uses Cafête (Roles)", 1)
    _p(doc, "The same login account can have different roles in different organizations.")
    _b(
        doc,
        [
            "Admin: manages organization data, cards, inventory, users/roles, and reports.",
            "Supervisor: supervises operations and typically performs/validates cash closing.",
            "Vendor/Cashier: sells items at the POS and views relevant sales screens.",
            "Parent: views children’s cards, purchases, and recharges; can initiate recharges for children.",
            "Cardholder: a person with a card (student/employee) who can view their own card activity.",
        ],
    )

    _h(doc, "4. Getting Started (Login Basics)", 1)
    _b(
        doc,
        [
            "You receive an invitation (usually sent by an Admin).",
            "Use the invitation link to create your password (signup is invitation-based).",
            "Login can accept: email, phone number, or a unique identifier + password.",
            "If you first login using a unique identifier and you have not changed your password yet, you may be forced to change it.",
        ],
    )
    _p(
        doc,
        "Note: There are OTP (one-time password) screens in the project, but in the current code OTP is not required "
        "for the login flow unless your deployment added custom steps.",
    )

    _h(doc, "5. Organization Switching (If You Have Multiple)", 1)
    _b(
        doc,
        [
            "If you are staff/admin, you may see an Organization switcher in the sidebar.",
            "Switching organization changes what data you see (cards, sales, inventory, parents/students, etc.).",
            "If something seems missing, confirm you are in the correct organization.",
        ],
    )

    _h(doc, "6. Daily Operations — Point of Sale (POS)", 1)
    _p(doc, "The POS screen is where staff sell products and charge a card account.")
    _h(doc, "6.1 Typical Sale Workflow", 2)
    _b(
        doc,
        [
            "Open Point of Sale from the staff dashboard.",
            "Select the customer/card (scan QR if your setup supports scanning, or search/select the card).",
            "Find products (filter by category/subcategory) and add them to the cart.",
            "Adjust quantities (+ / -) and review the total.",
            "Checkout to create the sale and debit the card.",
        ],
    )
    _h(doc, "6.2 Limits and Common POS Messages", 2)
    _b(
        doc,
        [
            "Credit limit: the web checkout blocks if the card would drop below -3000 (organization policy in code).",
            "Daily student limit: the API POS enforces a daily spending limit of 900 for some student education levels.",
            "Insufficient stock: sales and inventory exits can fail if stock quantity is too low.",
        ],
    )

    _h(doc, "7. Card Accounts (Issuing, QR, Status)", 1)
    _h(doc, "7.1 Issuing a Card (Staff/Admin)", 2)
    _b(
        doc,
        [
            "Create a Card Account in the current organization.",
            "The system generates a card number using the organization card prefix and the next card number counter.",
            "For school organizations, newly created cards default to Student holder type; otherwise Employee.",
        ],
    )
    _h(doc, "7.2 Card QR Codes", 2)
    _b(
        doc,
        [
            "Each card has a QR token (qr_hash) used to identify it at the POS.",
            "You can rotate the QR (re-issue) to invalidate older printed QR codes for that card.",
        ],
    )
    _h(doc, "7.3 Card Balance and History", 2)
    _b(
        doc,
        [
            "The balance is driven by transactions (debits for purchases, credits for completed recharges).",
            "Use the card detail/history screens to see purchases, recharges, and the transaction ledger.",
        ],
    )

    _h(doc, "8. Recharges (Top-ups)", 1)
    _h(doc, "8.1 Staff Recharge (Point of Recharge)", 2)
    _b(
        doc,
        [
            "Select a card and enter an amount.",
            "Choose payment method (cash or mobile).",
            "Cash recharges are marked completed immediately and the card balance is updated right away.",
        ],
    )
    _h(doc, "8.2 Parent Recharge (For Children)", 2)
    _b(
        doc,
        [
            "Parents can open Recharge as Parent and select the child’s card account.",
            "Parents can only recharge cards linked to their children within the current organization.",
        ],
    )
    _h(doc, "8.3 Mobile Payments (If Enabled)", 2)
    _b(
        doc,
        [
            "The app can initiate a mobile payment with a payment provider and create a pending recharge reference.",
            "Final credit to the card depends on payment callbacks/verification configured in your deployment.",
        ],
    )

    _h(doc, "9. Inventory", 1)
    _p(
        doc,
        "Inventory tracks product stock levels. Sales automatically create an inventory exit movement and reduce stock quantities.",
    )
    _h(doc, "9.1 Inventory Movements (Entries/Exits)", 2)
    _b(
        doc,
        [
            "Entry movement: increases stock (e.g., restocking).",
            "Exit movement: decreases stock (e.g., wastage, manual write-off).",
            "Sales: create exit movements automatically from sold items.",
        ],
    )
    _h(doc, "9.2 Inventory Audits (Count & Reconcile)", 2)
    _b(
        doc,
        [
            "Use audits to count physical stock and record differences.",
            "Applying audit adjustments updates stock quantities to match the audited count.",
        ],
    )

    _h(doc, "10. Cash Closing (End of Day)", 1)
    _p(
        doc,
        "Cash closing is used to count physical cash (by denomination) and compare it with the expected amount.",
    )
    _b(
        doc,
        [
            "Create a cash closing session and fill in counts for each denomination.",
            "The system totals what you counted and compares it to the expected balance for the day.",
            "In the current code, expected balance comes from completed card recharges for that date.",
        ],
    )

    _h(doc, "11. Reporting & Analytics", 1)
    _b(
        doc,
        [
            "Sales analytics: totals, trends, and details per sale.",
            "Inventory analytics: movement and audit reporting.",
            "Card analytics: purchases, recharges, transactions, and snapshots.",
        ],
    )
    _p(
        doc,
        "Some “System Settings / Reports” UI tabs exist as templates but may be placeholders depending on your deployment.",
    )

    _h(doc, "12. Data Import / Export (Admin)", 1)
    _b(
        doc,
        [
            "Many list screens support exporting data and importing CSV files (admin-style CRUD).",
            "There are platform-level finance export flows (exports are written under the media/exports directory).",
        ],
    )

    _h(doc, "13. Troubleshooting (Common Issues)", 1)

    _h(doc, "13.1 I cannot see the right data", 2)
    _b(
        doc,
        [
            "Check that you are in the correct organization (switcher).",
            "Confirm your role for that organization (ask an Admin if needed).",
        ],
    )

    _h(doc, "13.2 Login problems", 2)
    _b(
        doc,
        [
            "Make sure you are using the correct identifier: email, phone number, or unique identifier.",
            "If you logged in with a unique identifier and are forced to change password, complete the change-password screen.",
            "If your invitation link expired, ask an Admin to send a new invitation.",
        ],
    )

    _h(doc, "13.3 POS checkout fails", 2)
    _b(
        doc,
        [
            "Credit limit exceeded: recharge the card or reduce the cart.",
            "Daily limit exceeded (students): reduce the cart or sell on a different day if policy allows.",
            "Insufficient stock: restock or correct inventory quantities before selling.",
        ],
    )

    _h(doc, "13.4 Balance looks wrong", 2)
    _b(
        doc,
        [
            "Check the transaction ledger (debits/credits) rather than relying on the displayed balance alone.",
            "Confirm whether a mobile recharge is still pending (it may need provider confirmation/verification).",
            "If a sale total was edited, the system syncs the linked transaction amount, but historical data issues may still require admin review.",
        ],
    )

    _h(doc, "13.5 Parent cannot see a child’s card", 2)
    _b(
        doc,
        [
            "The child must have a card account created in the same organization.",
            "The parent-child linkage must exist (families/relationships).",
            "Admins can run data-linking utilities if migration data is incomplete.",
        ],
    )

    _h(doc, "14. What’s Not Clearly Implemented in the Current Code", 1)
    _p(
        doc,
        "The README mentions features like menu planning, meal scheduling, dietary restrictions, and internal messaging/notifications. "
        "In the current repository, the strongest implemented features are card/POS/inventory/recharge/cash-closing workflows. "
        "If you need a guide for meal planning or messaging, confirm whether you have additional modules or a newer branch.",
    )

    _h(doc, "15. Glossary", 1)
    _b(
        doc,
        [
            "POS: Point of Sale — the selling screen used by staff.",
            "Recharge: adding funds to a card account.",
            "Debit: removing funds (purchase).",
            "Credit: adding funds (recharge).",
            "Inventory movement: a stock change event (entry or exit).",
        ],
    )

    return doc


def build_doc_fr() -> Document:
    doc = Document()

    doc.add_heading("La Cafête — Guide utilisateur (Formation & Dépannage)", level=0)
    _p(doc, f"Généré le : {date.today().isoformat()}")
    _p(
        doc,
        "Ce guide est généré à partir du code source actuel de l’application Cafête. "
        "Il décrit ce que l’application fait aujourd’hui (et non des fonctionnalités marketing ou prévues).",
    )

    _h(doc, "1. Présentation", 1)
    _p(
        doc,
        "Cafête est un système de gestion d’opérations de cantine/points de vente scolaires orienté "
        "sur les achats par carte, les recharges (top-ups), l’inventaire (stock) et la clôture de caisse en fin de journée. "
        "Il prend en charge plusieurs organisations (ex. plusieurs écoles/campus) et un accès par rôles.",
    )

    _h(doc, "2. Concepts clés (en termes simples)", 1)
    _b(
        doc,
        [
            "Organisation : une école/campus/structure qui exploite une cantine/un point de vente. La plupart des données sont séparées par organisation.",
            "Rôle : ce que l’utilisateur a le droit de faire (parent, porteur de carte, caissier, vendeur, superviseur, admin).",
            "Compte carte : un portefeuille lié à une personne (élève/employé) utilisé pour payer au point de vente.",
            "Recharge : ajouter de l’argent sur une carte (espèces ou paiement mobile).",
            "Journal des transactions : historique des débits/crédits qui détermine aussi le solde de la carte.",
            "Vente : un panier/encaissement au POS (produits + quantités + total).",
            "Mouvement de stock : une entrée/sortie de stock (les ventes créent automatiquement des sorties).",
            "Clôture de caisse : comptage des espèces en fin de journée et comparaison avec le montant attendu.",
        ],
    )

    _h(doc, "3. Qui utilise Cafête (rôles)", 1)
    _p(doc, "Le même compte de connexion peut avoir des rôles différents selon l’organisation.")
    _b(
        doc,
        [
            "Admin : gère les données de l’organisation, les cartes, le stock, les utilisateurs/rôles et les rapports.",
            "Superviseur : supervise les opérations et réalise/valide généralement les clôtures de caisse.",
            "Vendeur/Caissier : effectue les ventes au POS et consulte les écrans de ventes nécessaires.",
            "Parent : consulte les cartes des enfants, les achats et les recharges ; peut initier des recharges pour les enfants.",
            "Porteur de carte : personne avec une carte (élève/employé) pouvant consulter sa propre activité.",
        ],
    )

    _h(doc, "4. Bien démarrer (connexion)", 1)
    _b(
        doc,
        [
            "Vous recevez une invitation (souvent envoyée par un Admin).",
            "Utilisez le lien d’invitation pour définir votre mot de passe (inscription sur invitation).",
            "La connexion accepte : email, numéro de téléphone, ou identifiant unique + mot de passe.",
            "Si vous vous connectez la première fois avec un identifiant unique et que vous n’avez pas encore changé votre mot de passe, l’application peut vous forcer à le changer.",
        ],
    )
    _p(
        doc,
        "Remarque : l’application contient des écrans OTP (code à usage unique), mais dans le code actuel l’OTP n’est pas "
        "imposé dans le flux de connexion, sauf si votre déploiement a ajouté une étape spécifique.",
    )

    _h(doc, "5. Changer d’organisation (si vous en avez plusieurs)", 1)
    _b(
        doc,
        [
            "Si vous êtes staff/admin, vous pouvez voir un sélecteur d’organisation dans la barre latérale.",
            "Changer d’organisation change les données visibles (cartes, ventes, stock, parents/élèves, etc.).",
            "Si des éléments semblent manquants, vérifiez que vous êtes dans la bonne organisation.",
        ],
    )

    _h(doc, "6. Opérations quotidiennes — Point de vente (POS)", 1)
    _p(doc, "Le POS est l’écran utilisé par le personnel pour vendre des produits et débiter une carte.")
    _h(doc, "6.1 Déroulé typique d’une vente", 2)
    _b(
        doc,
        [
            "Ouvrir le Point de vente depuis le tableau de bord staff.",
            "Sélectionner le client/la carte (scanner le QR si la configuration le permet, sinon rechercher/sélectionner la carte).",
            "Trouver les produits (filtres par catégorie/sous-catégorie) et les ajouter au panier.",
            "Ajuster les quantités (+ / -) et vérifier le total.",
            "Valider le panier pour créer la vente et débiter la carte.",
        ],
    )
    _h(doc, "6.2 Limites et messages fréquents", 2)
    _b(
        doc,
        [
            "Limite de crédit : le checkout web bloque si le solde descendrait en dessous de -3000 (politique codée).",
            "Plafond journalier élève : l’API POS impose un plafond de dépense de 900 par jour pour certains niveaux.",
            "Stock insuffisant : les ventes/sorties de stock peuvent échouer si la quantité en stock est trop faible.",
        ],
    )

    _h(doc, "7. Comptes cartes (création, QR, statut)", 1)
    _h(doc, "7.1 Créer/attribuer une carte (staff/admin)", 2)
    _b(
        doc,
        [
            "Créer un compte carte dans l’organisation actuelle.",
            "Le système génère un numéro de carte à partir du préfixe de l’organisation et d’un compteur.",
            "Pour une organisation de type école, les cartes créées sont de type Élève ; sinon de type Employé.",
        ],
    )
    _h(doc, "7.2 QR Code de la carte", 2)
    _b(
        doc,
        [
            "Chaque carte a un jeton QR (qr_hash) utilisé pour l’identifier au POS.",
            "Vous pouvez renouveler/faire tourner le QR pour invalider d’anciens QR imprimés.",
        ],
    )
    _h(doc, "7.3 Solde et historique", 2)
    _b(
        doc,
        [
            "Le solde est piloté par les transactions (débits = achats, crédits = recharges complétées).",
            "Consultez l’historique de la carte pour voir achats, recharges et le journal des transactions.",
        ],
    )

    _h(doc, "8. Recharges", 1)
    _h(doc, "8.1 Recharge par le personnel (Point de recharge)", 2)
    _b(
        doc,
        [
            "Sélectionner une carte et saisir un montant.",
            "Choisir la méthode de paiement (espèces ou mobile).",
            "Les recharges en espèces sont marquées comme complétées immédiatement et le solde est mis à jour tout de suite.",
        ],
    )
    _h(doc, "8.2 Recharge parent (pour les enfants)", 2)
    _b(
        doc,
        [
            "Le parent peut ouvrir l’écran de recharge parent et sélectionner la carte de l’enfant.",
            "Le parent ne peut recharger que les cartes liées à ses enfants dans l’organisation actuelle.",
        ],
    )
    _h(doc, "8.3 Paiement mobile (si activé)", 2)
    _b(
        doc,
        [
            "L’application peut initier un paiement mobile via un prestataire et créer une recharge en attente avec une référence.",
            "Le crédit final sur la carte dépend des callbacks/validations configurés dans votre déploiement.",
        ],
    )

    _h(doc, "9. Inventaire (stock)", 1)
    _p(
        doc,
        "L’inventaire suit les niveaux de stock. Les ventes créent automatiquement des sorties de stock et diminuent les quantités.",
    )
    _h(doc, "9.1 Mouvements de stock (entrées/sorties)", 2)
    _b(
        doc,
        [
            "Entrée : augmente le stock (ex. réapprovisionnement).",
            "Sortie : diminue le stock (ex. casse/perte, sortie manuelle).",
            "Ventes : créent automatiquement des sorties à partir des articles vendus.",
        ],
    )
    _h(doc, "9.2 Inventaires (comptage & ajustement)", 2)
    _b(
        doc,
        [
            "Utiliser les inventaires pour compter le stock physique et noter les écarts.",
            "L’application des ajustements met à jour le stock pour correspondre au comptage.",
        ],
    )

    _h(doc, "10. Clôture de caisse (fin de journée)", 1)
    _p(
        doc,
        "La clôture de caisse sert à compter les espèces (par coupures) et à comparer avec le montant attendu.",
    )
    _b(
        doc,
        [
            "Créer une clôture de caisse et renseigner le nombre de billets/pièces par coupure.",
            "Le système calcule le total compté et le compare au solde attendu de la journée.",
            "Dans le code actuel, le solde attendu provient du total des recharges complétées à cette date.",
        ],
    )

    _h(doc, "11. Rapports & analyses", 1)
    _b(
        doc,
        [
            "Analyses des ventes : totaux, tendances et détails par vente.",
            "Analyses d’inventaire : rapports sur mouvements et inventaires.",
            "Analyses des cartes : achats, recharges, transactions et snapshots.",
        ],
    )
    _p(
        doc,
        "Certaines sections UI « Paramètres système / Rapports » existent sous forme de modèles (templates) et peuvent être des placeholders selon votre déploiement.",
    )

    _h(doc, "12. Import / Export de données (admin)", 1)
    _b(
        doc,
        [
            "Beaucoup d’écrans de listes permettent d’exporter et d’importer des fichiers CSV (CRUD admin).",
            "Il existe des exports financiers au niveau plateforme (les exports sont écrits sous media/exports).",
        ],
    )

    _h(doc, "13. Dépannage (problèmes courants)", 1)

    _h(doc, "13.1 Je ne vois pas les bonnes données", 2)
    _b(
        doc,
        [
            "Vérifiez l’organisation active (sélecteur).",
            "Confirmez votre rôle dans cette organisation (demandez à un Admin si besoin).",
        ],
    )

    _h(doc, "13.2 Problèmes de connexion", 2)
    _b(
        doc,
        [
            "Vérifiez l’identifiant utilisé : email, téléphone, ou identifiant unique.",
            "Si vous êtes forcé de changer le mot de passe (identifiant unique), terminez l’écran de changement de mot de passe.",
            "Si le lien d’invitation a expiré, demandez un nouvel envoi à un Admin.",
        ],
    )

    _h(doc, "13.3 Le checkout POS échoue", 2)
    _b(
        doc,
        [
            "Limite de crédit dépassée : recharger la carte ou réduire le panier.",
            "Plafond journalier dépassé (élèves) : réduire le panier ou vendre un autre jour si la politique le permet.",
            "Stock insuffisant : réapprovisionner ou corriger le stock avant de vendre.",
        ],
    )

    _h(doc, "13.4 Le solde semble incorrect", 2)
    _b(
        doc,
        [
            "Vérifiez le journal des transactions (débits/crédits) plutôt que le solde affiché seul.",
            "Vérifiez si une recharge mobile est encore en attente (elle peut nécessiter une confirmation/validation du prestataire).",
            "Si le total d’une vente a été modifié, le système synchronise le montant de la transaction liée, mais des données historiques peuvent nécessiter une vérification admin.",
        ],
    )

    _h(doc, "13.5 Un parent ne voit pas la carte d’un enfant", 2)
    _b(
        doc,
        [
            "L’enfant doit avoir un compte carte dans la même organisation.",
            "Le lien parent-enfant doit exister (familles/relations).",
            "Les admins peuvent lancer des utilitaires de liaison si les données importées sont incomplètes.",
        ],
    )

    _h(doc, "14. Fonctionnalités pas clairement présentes dans ce code", 1)
    _p(
        doc,
        "Le README mentionne la planification de menus/repas, les restrictions alimentaires et une messagerie/notifications. "
        "Dans ce dépôt, les fonctionnalités les plus clairement implémentées concernent les cartes, le POS, l’inventaire, les recharges et la clôture de caisse. "
        "Si vous avez besoin d’un guide sur les menus ou la messagerie, vérifiez si vous avez d’autres modules ou une autre version du projet.",
    )

    _h(doc, "15. Glossaire", 1)
    _b(
        doc,
        [
            "POS : Point of Sale — écran de vente utilisé par le personnel.",
            "Recharge : ajout de fonds sur une carte.",
            "Débit : retrait de fonds (achat).",
            "Crédit : ajout de fonds (recharge).",
            "Mouvement de stock : événement de modification du stock (entrée ou sortie).",
        ],
    )

    return doc


def main() -> None:
    root = Path(__file__).resolve().parents[2]

    en_doc = build_doc_en()
    en_path = root / "Cafete_User_Guide.docx"
    en_doc.save(en_path)

    fr_doc = build_doc_fr()
    fr_path = root / "Cafete_Guide_Utilisateur.docx"
    fr_doc.save(fr_path)

    print(str(en_path))
    print(str(fr_path))


if __name__ == "__main__":
    main()
