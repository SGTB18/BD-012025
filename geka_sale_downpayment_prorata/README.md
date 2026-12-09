# GEKA - Déduction proportionnelle des acomptes (Odoo 19)

## Fonctionnement
1. Sur une commande avec acompte, l'utilisateur clique sur **Créer une facture > Facture normale**.
2. À la première facture, une boîte de dialogue demande : « Voulez-vous une facture avec déduction proportionnelle de l'acompte ? »
   - **Oui** : acompte déduit = acompte HT × (HT facturé cumulé ÷ HT de la commande) − acompte déjà déduit.
   - **Non** : comportement standard d'Odoo (tout l'acompte sur la première facture).
3. Le choix est enregistré sur la commande (onglet *Autres informations*, champ **Déduction des acomptes**) et s'applique aux factures suivantes sans nouvelle question. Seul un *Administrateur facturation* peut le modifier.
4. La facture qui solde la commande déduit le reste exact de l'acompte (arrondis absorbés).
5. Plusieurs acomptes : le même ratio s'applique à chacun.
6. Avoirs : un avoir sur une facture partielle rend disponible la part d'acompte qu'elle avait déduite.
7. TVA : la ligne d'acompte déduite garde les taxes de l'acompte d'origine, recalculées sur le montant proratisé.
8. Présentation (modes proportionnel et standard) : la ligne d'acompte déduite affiche une quantité de 1 et un prix négatif (ex. 1 × -150,00 €), avec le libellé standard de l'acompte, sans pourcentage. Si la facture devient un avoir (acompte supérieur au montant facturé), la quantité reste positive et le prix devient positif (ex. 1 × 600,00 €). En mode standard, les montants de TVA mémorisés de l'acompte sont conservés.

## Commandes existantes
À l'installation, les commandes avec acompte qui ont déjà une facture normale passent en mode « Standard » : la question n'est pas posée. Un administrateur facturation peut passer une commande en « Proportionnelle » ; le calcul cumulatif rattrape alors le reste d'acompte sur les factures suivantes.

## Installation sur Odoo.sh
1. Copier le dossier `geka_sale_downpayment_prorata` à la racine du dépôt GitHub du projet Odoo.sh (ou dans le sous-dossier d'addons utilisé).
2. Pousser sur une branche **staging**, attendre le build, puis installer le module depuis *Applications* (mettre à jour la liste des applications).
3. Tester sur le staging (copie de la production), puis fusionner vers la branche de production et installer le module.

Dépendance : `sale` uniquement (fonctionne avec `sale_stock` : la facture reprend les quantités livrées des bons de livraison validés).
