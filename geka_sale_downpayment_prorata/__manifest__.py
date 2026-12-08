{
    "name": "GEKA - Déduction proportionnelle des acomptes",
    "summary": "Déduit l'acompte au prorata du montant facturé sur chaque facture partielle",
    "description": """
Déduction proportionnelle des acomptes sur les factures partielles
=================================================================

* À la première facture normale d'une commande ayant un acompte, une boîte de
  dialogue demande si l'acompte doit être déduit au prorata.
* Le choix est mémorisé sur la commande et appliqué à toutes les factures
  suivantes. Seul un responsable facturation peut le modifier ensuite.
* Acompte déduit = acompte HT x (montant HT cumulé facturé / montant HT de la
  commande) - acompte déjà déduit. La dernière facture solde le reste exact.
* Les avoirs restituent la part d'acompte qu'ils annulent.
""",
    "version": "19.0.1.0.0",
    "category": "Sales/Sales",
    "author": "CMEN",
    "license": "LGPL-3",
    "depends": ["sale"],
    "data": [
        "security/ir.model.access.csv",
        "views/sale_order_views.xml",
        "wizard/sale_dp_deduction_choice_views.xml",
    ],
    "post_init_hook": "post_init_hook",
    "installable": True,
    "application": False,
}
