from odoo import models

from .sale_order import DP_CONTEXT_KEY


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
        res = super()._prepare_invoice_line(**optional_values)
        amounts = self.env.context.get(DP_CONTEXT_KEY) or {}
        if self.is_downpayment and not self.display_type and self.id in amounts:
            # Présentation GEKA : quantité positive et prix négatif, libellé
            # standard de l'acompte (sans pourcentage). Le montant de la ligne
            # (quantité x prix) est identique à celui du standard Odoo.
            res.update({
                "quantity": 1.0,
                "price_unit": -amounts[self.id],
                # Les taxes sont recalculées sur le montant proratisé.
                "extra_tax_data": None,
            })
        return res
