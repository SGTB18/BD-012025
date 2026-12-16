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
8. Présentation (modes proportionnel et standard) : celle d'Odoo, quantité -1 et prix positif (ex. -1 × 150,00 €), avec le libellé standard de l'acompte, sans pourcentage.

9. Plusieurs lignes d'acompte (marchandise et fret) : si une déduction a été imputée à la main sur la mauvaise ligne, les factures suivantes compensent entre lignes de même taux de TVA. Le total déduit est le même, sans ligne d'acompte positive.
10. Factures modifiées à la main : le montant et la référence de l'acompte sont toujours lus sur la facture d'acompte. Ils ne changent plus si une déduction est saisie en 1 × prix négatif, si une ligne d'acompte est supprimée ou si des articles sont ajoutés sans lien avec la commande.

## Versions
- **19.0.1.2.0** : corrige l'acompte remis à 0 ou ajouté au lieu d'être déduit (commandes à plusieurs lignes d'acompte), la référence de la facture d'acompte qui disparaissait du libellé et les déductions non comptées sur les factures saisies à la main. La mise à jour rétablit les lignes d'acompte des commandes S01133, S01135, S01201 et S01208 ; aucune facture n'est modifiée.
- **19.0.1.1.0** : première version en production.

## Commandes existantes
À l'installation, les commandes avec acompte qui ont déjà une facture normale passent en mode « Standard » : la question n'est pas posée. Un administrateur facturation peut passer une commande en « Proportionnelle » ; le calcul cumulatif rattrape alors le reste d'acompte sur les factures suivantes.

## Installation sur Odoo.sh
1. Copier le dossier `geka_sale_downpayment_prorata` à la racine du dépôt GitHub du projet Odoo.sh (ou dans le sous-dossier d'addons utilisé).
2. Pousser sur une branche **staging**, attendre le build, puis installer le module depuis *Applications* (mettre à jour la liste des applications).
3. Tester sur le staging (copie de la production), puis fusionner vers la branche de production et installer le module.

Dépendance : `sale` uniquement (fonctionne avec `sale_stock` : la facture reprend les quantités livrées des bons de livraison validés).
