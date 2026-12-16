from odoo import models

from .sale_order import DP_CONTEXT_KEY

# Contexte : ne regarder que la facture d'acompte d'origine (voir _get_invoice_lines).
DP_ORIGIN_KEY = "geka_dp_origin_only"


class SaleOrderLine(models.Model):
    _inherit = "sale.order.line"

    # ------------------------------------------------------------------
    # Reconnaître la facture d'acompte d'origine
    # ------------------------------------------------------------------
    def _dp_is_origin_invoice_line(self, inv_line):
        """La ligne vient-elle de la facture d'acompte (ou de son avoir), et non d'une
        facture qui déduit l'acompte ?

        Le test « facture d'acompte » d'Odoo ne suffit pas : il répond oui pour une
        facture dont les articles ont été saisis à la main, sans lien avec la commande.
        Le montant de la ligne tranche : positif sur la facture d'acompte, négatif sur
        une déduction, que celle-ci soit en -1 x prix positif ou en 1 x prix négatif."""
        return (
            inv_line.quantity * inv_line.price_unit > 0
            and inv_line.move_id._is_downpayment()
        )

    def _dp_get_origin_invoice_lines(self):
        self.ensure_one()
        return self.invoice_lines.filtered(self._dp_is_origin_invoice_line)

    def _get_invoice_lines(self):
        lines = super()._get_invoice_lines()
        if self.is_downpayment and self.env.context.get(DP_ORIGIN_KEY):
            lines = lines.filtered(self._dp_is_origin_invoice_line)
        return lines

    # ------------------------------------------------------------------
    # Libellé et montant de l'acompte sur la commande
    # ------------------------------------------------------------------
    def _get_downpayment_description(self):
        """Libellé standard d'Odoo, mais calculé sur la seule facture d'acompte.

        Odoo n'affiche la référence que s'il trouve une seule facture à quantité
        positive : une déduction saisie en 1 x prix négatif la faisait disparaître."""
        self.ensure_one()
        if not self.display_type:
            origin = self._dp_get_origin_invoice_lines()
            if origin:
                # Champ calculé lu avant de changer de contexte.
                origin.move_id.mapped("payment_state")
                self = self.with_context(**{DP_ORIGIN_KEY: True})
        return super(SaleOrderLine, self)._get_downpayment_description()

    def _get_downpayment_line_price_unit(self, invoices):
        """Montant de l'acompte, recalculé par Odoo à chaque validation de facture.

        Odoo écarte les factures liées aux autres lignes de la commande. Avec plusieurs
        lignes d'acompte (marchandise et fret), il écartait aussi la facture d'acompte
        elle-même, et le montant retombait à 0. On n'écarte ici que les déductions."""
        origin = self._dp_get_origin_invoice_lines()
        if any(line.move_id.state == "posted" for line in origin):
            invoices = set((self.invoice_lines - origin).move_id)
        return super()._get_downpayment_line_price_unit(invoices)

    # ------------------------------------------------------------------
    # Déduit / reste
    # ------------------------------------------------------------------
    def _dp_get_deducted_amount(self):
        """Montant HT de cet acompte déjà déduit sur les factures normales et avoirs
        (brouillons compris, factures annulées exclues).

        Le calcul porte sur quantité x prix : il reste juste quelle que soit la
        présentation de la ligne (quantité -1 / prix positif comme dans le standard
        Odoo, ou quantité 1 / prix négatif sur des factures modifiées à la main)."""
        self.ensure_one()
        deducted = 0.0
        for inv_line in self.invoice_lines - self._dp_get_origin_invoice_lines():
            move = inv_line.move_id
            if move.state == "cancel":
                continue
            sign = 1.0 if move.move_type == "out_invoice" else -1.0
            deducted += sign * -inv_line.quantity * inv_line.price_unit
        return deducted

    def _dp_get_remaining_amount(self):
        self.ensure_one()
        return self.price_unit - self._dp_get_deducted_amount()

    def _dp_get_compensation_key(self):
        """Les lignes d'acompte de même taux de TVA peuvent se compenser entre elles."""
        self.ensure_one()
        return tuple(sorted(
            (tax.amount_type, tax.amount, tax.price_include) for tax in self.tax_ids
        ))

    def _prepare_invoice_line(self, **optional_values):
        res = super()._prepare_invoice_line(**optional_values)
        amounts = self.env.context.get(DP_CONTEXT_KEY) or {}
        if self.is_downpayment and not self.display_type and self.id in amounts:
            # Présentation standard Odoo : quantité -1 et prix positif, libellé
            # standard de l'acompte (sans pourcentage).
            res.update({
                "quantity": -1.0,
                "price_unit": amounts[self.id],
                # Les taxes sont recalculées sur le montant proratisé.
                "extra_tax_data": None,
            })
        return res
