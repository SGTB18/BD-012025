from odoo import _, models

from .sale_order import DP_CONTEXT_KEY


class SaleOrderLine(models.Model):
    _inherit = "sale.order.line"

    def _dp_get_deducted_amount(self):
        """Montant HT de cet acompte déjà déduit sur les factures normales et avoirs
        (brouillons compris, factures annulées exclues)."""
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
            amount = amounts[self.id]
            res.update({
                "quantity": -1.0,
                "price_unit": amount,
                # Les taxes sont recalculées sur le montant proratisé.
                "extra_tax_data": None,
            })
            if self.price_unit:
                percent = 100.0 * amount / self.price_unit
                res["name"] = _(
                    "%(name)s (déduction proportionnelle : %(percent)s %%)",
                    name=res.get("name") or "",
                    percent=f"{percent:.2f}".replace(".", ","),
                )
        return res
