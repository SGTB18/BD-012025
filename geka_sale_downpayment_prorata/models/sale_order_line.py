import copy

from odoo import models

from .sale_order import DP_CONTEXT_KEY


def dp_flip_line_values(quantity, price_unit, extra_tax_data):
    """Inverse le signe de la quantité et du prix d'une ligne d'acompte.

    Le montant (quantité x prix) et les montants de TVA mémorisés ne changent pas.
    La quantité et le prix mémorisés dans `extra_tax_data` sont inversés eux aussi :
    Odoo ne réutilise les montants de TVA exacts de la facture d'acompte que si la
    quantité et le prix de la ligne correspondent à ceux qu'il a mémorisés.
    """
    if extra_tax_data:
        extra_tax_data = copy.deepcopy(extra_tax_data)
        for field in ("quantity", "price_unit"):
            if extra_tax_data.get(field):
                extra_tax_data[field] = -extra_tax_data[field]
    return {
        "quantity": -quantity,
        "price_unit": -price_unit,
        "extra_tax_data": extra_tax_data,
    }


class SaleOrderLine(models.Model):
    _inherit = "sale.order.line"

    def _dp_get_deducted_amount(self):
        """Montant HT de cet acompte déjà déduit sur les factures normales et avoirs
        (brouillons compris, factures annulées exclues).

        Le calcul porte sur quantité x prix : il reste juste quelle que soit la
        présentation de la ligne (quantité 1 / prix négatif, ou quantité -1 / prix
        positif comme dans le standard Odoo)."""
        self.ensure_one()
        deducted = 0.0
        for inv_line in self.invoice_lines:
            move = inv_line.move_id
            if move.state == "cancel" or move._is_downpayment():
                continue
            sign = 1.0 if move.move_type == "out_invoice" else -1.0
            deducted += sign * -inv_line.quantity * inv_line.price_unit
        return deducted

    def _dp_get_remaining_amount(self):
        self.ensure_one()
        return self.price_unit - self._dp_get_deducted_amount()

    def _prepare_invoice_line(self, **optional_values):
        """Présentation GEKA de la ligne d'acompte déduit, dans les deux modes :
        quantité positive et prix négatif, libellé standard de l'acompte (sans
        pourcentage). Le montant de la ligne est celui du standard Odoo."""
        res = super()._prepare_invoice_line(**optional_values)
        if not self.is_downpayment or self.display_type:
            return res
        amounts = self.env.context.get(DP_CONTEXT_KEY) or {}
        if self.id in amounts:
            # Mode proportionnel : montant proratisé, taxes recalculées dessus.
            res.update({
                "quantity": 1.0,
                "price_unit": -amounts[self.id],
                "extra_tax_data": None,
            })
        elif res.get("quantity", 0.0) < 0:
            # Mode standard : Odoo prépare -1 x prix de l'acompte ; on présente
            # 1 x -prix en gardant les montants de TVA de la facture d'acompte.
            res.update(dp_flip_line_values(
                res["quantity"], res.get("price_unit", 0.0), res.get("extra_tax_data"),
            ))
        return res
