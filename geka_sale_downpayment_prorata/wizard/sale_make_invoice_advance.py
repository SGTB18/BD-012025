from odoo import _, models


class SaleAdvancePaymentInv(models.TransientModel):
    _inherit = "sale.advance.payment.inv"

    def create_invoices(self):
        """À la première facture normale d'une commande avec acompte, demander le mode
        de déduction avant de créer la facture."""
        self.ensure_one()
        if (
            self.advance_payment_method == "delivered"
            and self.deduct_down_payments
            and not self.env.context.get("geka_dp_choice_done")
        ):
            orders = self.sale_order_ids.filtered(
                lambda o: o.dp_deduction_mode == "undefined"
                and o._dp_has_remaining_downpayment()
            )
            if orders:
                self._check_amount_is_positive()
                choice = self.env["sale.dp.deduction.choice"].create({
                    "advance_wizard_id": self.id,
                    "order_ids": [(6, 0, orders.ids)],
                })
                return {
                    "name": _("Déduction de l'acompte"),
                    "type": "ir.actions.act_window",
                    "res_model": "sale.dp.deduction.choice",
                    "res_id": choice.id,
                    "view_mode": "form",
                    "views": [(False, "form")],
                    "target": "new",
                }
        return super().create_invoices()
