from odoo import fields, models


class SaleDpDeductionChoice(models.TransientModel):
    _name = "sale.dp.deduction.choice"
    _description = "Choix du mode de déduction des acomptes"

    advance_wizard_id = fields.Many2one("sale.advance.payment.inv", required=True, ondelete="cascade")
    order_ids = fields.Many2many("sale.order", string="Commandes", readonly=True)
    order_count = fields.Integer(compute="_compute_order_count")

    def _compute_order_count(self):
        for wizard in self:
            wizard.order_count = len(wizard.order_ids)

    def _apply(self, mode):
        self.ensure_one()
        self.order_ids.write({"dp_deduction_mode": mode})
        return self.advance_wizard_id.with_context(geka_dp_choice_done=True).create_invoices()

    def action_proportional(self):
        return self._apply("proportional")

    def action_standard(self):
        return self._apply("standard")
