from odoo import Command, models

from .sale_order_line import dp_flip_line_values


class AccountMove(models.Model):
    _inherit = "account.move"

    def action_switch_move_type(self):
        """Quand une facture devient un avoir (total négatif), Odoo inverse les
        quantités : la ligne d'acompte déduit passerait en quantité négative.
        On garde une quantité positive en inversant aussi le prix (montant inchangé)."""
        res = super().action_switch_move_type()
        for move in self:
            dp_lines = move.invoice_line_ids.filtered(
                lambda l: l.is_downpayment and l.display_type == "product" and l.quantity < 0
            )
            if dp_lines:
                move.write({
                    "line_ids": [
                        Command.update(line.id, dp_flip_line_values(
                            line.quantity, line.price_unit, line.extra_tax_data,
                        ))
                        for line in dp_lines
                    ]
                })
        return res
