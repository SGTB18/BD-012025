import logging

from odoo import _, api, fields, models
from odoo.exceptions import UserError
from odoo.tools import float_compare, float_is_zero

_logger = logging.getLogger(__name__)

DP_CONTEXT_KEY = "geka_dp_prorata_amounts"


class SaleOrder(models.Model):
    _inherit = "sale.order"

    dp_deduction_mode = fields.Selection(
        selection=[
            ("undefined", "À choisir à la première facture"),
            ("proportional", "Proportionnelle au montant facturé"),
            ("standard", "Standard Odoo (totale sur la première facture)"),
        ],
        string="Déduction des acomptes",
        default="undefined",
        required=True,
        copy=False,
        tracking=True,
        help="Mode de déduction des acomptes sur les factures normales de la commande. "
        "Choisi à la première facture, puis modifiable uniquement par un responsable "
        "facturation.",
    )

    # ------------------------------------------------------------------
    # Droits : une fois choisi, seul un responsable facturation peut changer le mode
    # ------------------------------------------------------------------
    def write(self, vals):
        if "dp_deduction_mode" in vals and not self.env.su and not self.env.user.has_group(
            "account.group_account_manager"
        ):
            locked = self.filtered(
                lambda o: o.dp_deduction_mode != "undefined"
                and o.dp_deduction_mode != vals["dp_deduction_mode"]
            )
            if locked:
                raise UserError(_(
                    "Le mode de déduction des acomptes de %(orders)s a déjà été choisi. "
                    "Seul un responsable facturation peut le modifier.",
                    orders=", ".join(locked.mapped("name")),
                ))
        return super().write(vals)

    # ------------------------------------------------------------------
    # Calcul
    # ------------------------------------------------------------------
    def _dp_get_downpayment_lines(self):
        """Lignes d'acompte réellement facturées. Une ligne dont la facture d'acompte a été
        supprimée ou modifiée n'a rien à déduire et ne doit pas compenser les autres."""
        self.ensure_one()
        return self.order_line.filtered(
            lambda l: l.is_downpayment
            and not l.display_type
            and l._dp_get_origin_invoice_lines()
        )

    def _dp_get_product_lines(self):
        self.ensure_one()
        return self.order_line.filtered(
            lambda l: not l.is_downpayment and not l.display_type and l.product_type != "combo"
        )

    def _dp_has_remaining_downpayment(self):
        self.ensure_one()
        return any(
            not line.currency_id.is_zero(line._dp_get_remaining_amount())
            for line in self._dp_get_downpayment_lines()
        )

    def _dp_compute_prorata_amounts(self, final=False):
        """Montant HT d'acompte à déduire, par ligne d'acompte, sur la prochaine facture.

        Calcul cumulatif, qui absorbe les arrondis et les avoirs :
            cible = acompte HT x (HT facturé après cette facture / HT de la commande)
            à déduire = cible - déjà déduit
        La dernière facture (tout est facturé) déduit le reste exact.

        :return: dict {sale.order.line id: montant HT à déduire}
        """
        self.ensure_one()
        amounts = {}
        dp_lines = self._dp_get_downpayment_lines()
        if not dp_lines:
            return amounts

        invoiceable = self._get_invoiceable_lines(final)
        precision = self.env["decimal.precision"].precision_get("Product Unit")
        product_lines = self._dp_get_product_lines()
        order_total = sum(product_lines.mapped("price_subtotal"))

        invoiced_after = 0.0
        fully_invoiced = True
        for line in product_lines:
            qty_after = line.qty_invoiced + (line.qty_to_invoice if line in invoiceable else 0.0)
            if float_compare(qty_after, line.product_uom_qty, precision_digits=precision) < 0:
                fully_invoiced = False
            if not float_is_zero(line.product_uom_qty, precision_digits=precision):
                invoiced_after += line.price_subtotal * qty_after / line.product_uom_qty

        if self.currency_id.is_zero(order_total):
            ratio = 1.0 if fully_invoiced else 0.0
        else:
            ratio = max(0.0, min(1.0, invoiced_after / order_total))

        for dp_line in dp_lines:
            currency = dp_line.currency_id
            dp_total = dp_line.price_unit
            deducted = dp_line._dp_get_deducted_amount()
            remaining = dp_total - deducted
            if fully_invoiced:
                amount = remaining
            else:
                amount = currency.round(dp_total * ratio) - deducted
                # Jamais plus que le reste, jamais plus rendu que déjà déduit.
                amount = max(-deducted, min(amount, remaining))
            amounts[dp_line.id] = currency.round(amount)
        return self._dp_compensate_amounts(dp_lines, amounts)

    def _dp_compensate_amounts(self, dp_lines, amounts):
        """Compense les lignes d'acompte trop déduites avec les autres.

        Si une déduction a été imputée à la main sur la mauvaise ligne d'acompte, le
        calcul rendrait le trop-déduit d'un côté et le reprendrait de l'autre. Entre
        lignes de même taux de TVA, seul le solde est déduit : le total est le même,
        sans ligne d'acompte positive sur la facture."""
        self.ensure_one()
        result = dict(amounts)
        for lines in dp_lines.grouped(lambda l: l._dp_get_compensation_key()).values():
            net = sum(amounts[line.id] for line in lines)
            # Lignes dans le sens du solde, réduites du montant des autres (mises à 0).
            sign = 1.0 if net >= 0 else -1.0
            to_absorb = sum(max(0.0, -sign * amounts[line.id]) for line in lines)
            if not to_absorb:
                continue
            for line in lines:
                value = max(0.0, sign * amounts[line.id])
                absorbed = min(value, to_absorb)
                to_absorb -= absorbed
                result[line.id] = line.currency_id.round(sign * (value - absorbed))
        return result

    # ------------------------------------------------------------------
    # Réparation
    # ------------------------------------------------------------------
    def _dp_repair_downpayment_lines(self):
        """Rétablit le montant et le libellé des lignes d'acompte de la commande à partir
        de la facture d'acompte. Aucune facture n'est modifiée."""
        for line in self.order_line.filtered(lambda l: l.is_downpayment and not l.display_type):
            if not any(l.move_id.state == "posted" for l in line._dp_get_origin_invoice_lines()):
                continue
            old_name, old_price = line.name, line.price_unit
            price = line._get_downpayment_line_price_unit(set())
            if line.currency_id.compare_amounts(price, old_price) and not line.order_id.locked:
                line.price_unit = price
            line._compute_name()
            _logger.info(
                "Acompte %s (ligne %s) : %.3f -> %.3f, %r -> %r",
                line.order_id.name, line.id, old_price, line.price_unit, old_name, line.name,
            )

    # ------------------------------------------------------------------
    # Surcharges de la facturation standard
    # ------------------------------------------------------------------
    def _get_invoiceable_lines(self, final=False):
        lines = super()._get_invoiceable_lines(final)
        amounts = self.env.context.get(DP_CONTEXT_KEY)
        if amounts:
            lines = lines.filtered(
                lambda l: not (
                    l.is_downpayment
                    and not l.display_type
                    and l.id in amounts
                    and l.currency_id.is_zero(amounts[l.id])
                )
            )
        return lines

    def _create_invoices(self, grouped=False, final=False, date=None):
        amounts = {}
        if final:
            for order in self.filtered(lambda o: o.dp_deduction_mode == "proportional"):
                amounts.update(order._dp_compute_prorata_amounts(final=final))
        if amounts:
            self = self.with_context(**{DP_CONTEXT_KEY: amounts})
        moves = super()._create_invoices(grouped=grouped, final=final, date=date)
        return moves.with_context(**{DP_CONTEXT_KEY: None}) if amounts else moves
