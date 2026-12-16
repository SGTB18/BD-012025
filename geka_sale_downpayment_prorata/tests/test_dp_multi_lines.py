from odoo import Command
from odoo.tests import tagged

from odoo.addons.sale.tests.common import TestSaleCommon


@tagged("-at_install", "post_install")
class TestDownPaymentMultiLines(TestSaleCommon):
    """Commandes avec deux lignes d'acompte (marchandise et fret) et factures modifiées à
    la main : déductions en 1 x prix négatif, ligne d'acompte supprimée, fret saisi sans
    lien avec la commande. Les montants sont ceux de la commande S01208."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        tax = cls.company_data["default_tax_sale"]
        cls.tax_goods = tax.copy({"name": "0% export biens", "amount": 0.0})
        cls.tax_service = tax.copy({"name": "0% export services", "amount": 0.0})
        cls.goods, cls.freight = cls.env["product.product"].create([
            {"name": "Marchandise", "type": "service", "invoice_policy": "delivery"},
            {"name": "Fret", "type": "service", "invoice_policy": "order"},
        ])
        cls.order, cls.dp_invoice = cls._create_order([
            (cls.goods, 16700, 0.92),
            (cls.goods, 28200, 0.22),
            (cls.goods, 400, 17.2),
            (cls.freight, 1, 1200.19),
        ])
        cls.pto, cls.piton, cls.ruban, cls.fret = cls.order._dp_get_product_lines()
        cls.dp_goods, cls.dp_freight = cls.order._dp_get_downpayment_lines()

    @classmethod
    def _create_order(cls, lines):
        order = cls.env["sale.order"].create({
            "partner_id": cls.partner_a.id,
            "order_line": [
                Command.create({
                    "product_id": product.id,
                    "product_uom_qty": qty,
                    "price_unit": price,
                    "tax_ids": [Command.set(
                        (cls.tax_service if product == cls.freight else cls.tax_goods).ids
                    )],
                })
                for product, qty, price in lines
            ],
        })
        order.action_confirm()
        cls._wizard(order, advance_payment_method="percentage", amount=30).create_invoices()
        invoice = order.invoice_ids
        invoice.action_post()
        order.dp_deduction_mode = "proportional"
        return order, invoice

    @classmethod
    def _wizard(cls, order, **vals):
        ctx = {"active_model": "sale.order", "active_ids": order.ids, "active_id": order.id}
        return cls.env["sale.advance.payment.inv"].with_context(**ctx).create(
            {"advance_payment_method": "delivered", **vals})

    def _invoice(self, order=None):
        order = order or self.order
        before = order.invoice_ids
        self._wizard(order).create_invoices()
        invoice = order.invoice_ids - before
        self.assertEqual(len(invoice), 1)
        return invoice

    def _dp_lines(self, invoice):
        return invoice.invoice_line_ids.filtered(
            lambda l: l.is_downpayment and l.display_type == "product"
        )

    def _edit(self, invoice, dp_line, amount, freight_qty=0.0):
        """Saisie constatée : une seule ligne d'acompte gardée, en 1 x prix négatif."""
        freight = invoice.invoice_line_ids.filtered(lambda l: l.product_id == self.freight)
        if freight_qty:
            freight.quantity = freight_qty
        else:
            freight.unlink()
        lines = self._dp_lines(invoice)
        kept = lines.filtered(lambda l: l.sale_line_ids == dp_line)
        (lines - kept).unlink()
        kept.write({"quantity": 1.0, "price_unit": -amount})

    def _assert_reference(self, record, invoice=None):
        self.assertIn((invoice or self.dp_invoice).payment_reference, record.name)

    def _invoice_until_last(self):
        self.ruban.qty_delivered = 400
        inv1 = self._invoice()
        self.assertAlmostEqual(inv1.amount_untaxed, 5656.13, 2)
        self._edit(inv1, self.dp_goods, 2064.0)
        self.pto.qty_delivered = 16700
        inv2 = self._invoice()
        self.assertAlmostEqual(inv2.amount_untaxed, 11594.94, 2)
        self._edit(inv2, self.dp_goods, 4609.2)
        inv2.action_post()
        inv3 = self._invoice()
        self._edit(inv3, self.dp_freight, 180.03, freight_qty=0.5)
        inv3.action_post()
        inv1.action_post()
        self.piton.qty_delivered = 28200
        return inv1 + inv2 + inv3

    def test_amount_and_label_survive_manual_edits(self):
        self._invoice_until_last()
        self.assertAlmostEqual(self.dp_goods.price_unit, 8534.4, 2)
        self.assertAlmostEqual(self.dp_freight.price_unit, 360.057, 3)
        self._assert_reference(self.dp_goods)
        self._assert_reference(self.dp_freight)

        last = self._invoice()
        goods_line, freight_line = self._dp_lines(last)
        self.assertEqual((goods_line.quantity, freight_line.quantity), (-1.0, -1.0))
        self.assertAlmostEqual(goods_line.price_unit, 1861.2, 2)
        self.assertAlmostEqual(freight_line.price_unit, 180.03, 2)
        self._assert_reference(goods_line)
        self._assert_reference(freight_line)
        # 6 204,00 de marchandise + 600,10 de fret - 1 861,20 - 180,03
        self.assertAlmostEqual(last.amount_untaxed, 4762.87, 2)
        last.action_post()
        for line in self.dp_goods + self.dp_freight:
            self.assertTrue(line.currency_id.is_zero(line._dp_get_remaining_amount()))
            self._assert_reference(line)

    def test_draft_and_cancel_keep_label(self):
        self.ruban.qty_delivered = 400
        invoice = self._invoice()
        self._edit(invoice, self.dp_goods, 2064.0)
        invoice.action_post()
        invoice.button_draft()
        self._assert_reference(self.dp_goods)
        invoice.button_cancel()
        self._assert_reference(self.dp_goods)
        self.assertAlmostEqual(self.dp_goods.price_unit, 8534.4, 2)
        self.assertAlmostEqual(self.dp_goods._dp_get_deducted_amount(), 0.0)

    def test_draft_down_payment_label(self):
        """Tant que la facture d'acompte est en brouillon, le libellé reste celui d'Odoo."""
        self.dp_invoice.button_draft()
        self.assertIn("Draft", self.dp_goods.name)
        self.dp_invoice.action_post()
        self._assert_reference(self.dp_goods)

    def test_invoice_with_lines_not_linked_to_order(self):
        """Fret saisi à la main (sans lien avec la commande) : la déduction est comptée."""
        self.ruban.qty_delivered = 400
        invoice = self._invoice()
        self._edit(invoice, self.dp_goods, 1200.0)
        invoice.invoice_line_ids.filtered(lambda l: l.sale_line_ids and not l.is_downpayment).unlink()
        invoice.invoice_line_ids = [Command.create({
            "name": "Fret maritime", "quantity": 1, "price_unit": 4000.0,
            "tax_ids": [Command.set(self.tax_service.ids)],
        })]
        self.assertTrue(invoice._is_downpayment(), "Cas visé : Odoo la prend pour un acompte")
        invoice.action_post()
        self.assertAlmostEqual(self.dp_goods.price_unit, 8534.4, 2)
        self.assertAlmostEqual(self.dp_goods._dp_get_deducted_amount(), 1200.0, 2)
        self._assert_reference(self.dp_goods)

        # Son avoir rend les 1 200
        invoice._reverse_moves(cancel=True)
        self.assertAlmostEqual(self.dp_goods.price_unit, 8534.4, 2)
        self.assertAlmostEqual(self.dp_goods._dp_get_deducted_amount(), 0.0, 2)

    def test_over_deducted_line_is_compensated(self):
        """Marchandise déduite sur la ligne d'acompte du fret : pas de ligne positive."""
        self.ruban.qty_delivered = 400
        inv1 = self._invoice()
        self._edit(inv1, self.dp_freight, 2064.0)
        inv1.action_post()
        self.assertLess(self.dp_freight._dp_get_remaining_amount(), 0.0)

        self.pto.qty_delivered = 16700
        inv2 = self._invoice()
        line = self._dp_lines(inv2)
        self.assertEqual(line.sale_line_ids, self.dp_goods)
        self.assertEqual(line.quantity, -1.0)
        # Cumul facturé 6 880 + 15 364 + 1 200,19 = 23 444,19, acompte 30 % = 7 033,25
        self.assertAlmostEqual(line.price_unit, 7033.25 - 2064.0, 2)
        inv2.action_post()

        self.piton.qty_delivered = 28200
        last = self._invoice()
        line = self._dp_lines(last)
        self.assertEqual(line.sale_line_ids, self.dp_goods)
        # Au total, exactement l'acompte facturé
        deducted = sum(
            l._dp_get_deducted_amount() for l in self.dp_goods + self.dp_freight)
        self.assertAlmostEqual(deducted, self.dp_invoice.amount_untaxed, 2)

    def test_no_compensation_between_tax_rates(self):
        order, _invoice = self.order, self.dp_invoice
        self.dp_freight.tax_ids = self.company_data["default_tax_sale"]
        amounts = {self.dp_goods.id: 100.0, self.dp_freight.id: -40.0}
        lines = self.dp_goods + self.dp_freight
        self.assertEqual(order._dp_compensate_amounts(lines, amounts), amounts)
        self.dp_freight.tax_ids = self.tax_service
        self.assertEqual(
            order._dp_compensate_amounts(lines, amounts),
            {self.dp_goods.id: 60.0, self.dp_freight.id: 0.0})
        # Solde à rendre (avoir) : même règle dans l'autre sens
        self.assertEqual(
            order._dp_compensate_amounts(
                lines, {self.dp_goods.id: 30.0, self.dp_freight.id: -40.0}),
            {self.dp_goods.id: 0.0, self.dp_freight.id: -10.0})

    def test_down_payment_line_never_invoiced(self):
        """Ligne d'acompte retirée de la facture d'acompte : ni déduite, ni compensée."""
        self.dp_invoice.button_draft()
        self._dp_lines(self.dp_invoice).filtered(
            lambda l: l.sale_line_ids == self.dp_freight).unlink()
        self.dp_invoice.action_post()
        self.assertFalse(self.dp_freight.invoice_lines)
        self.assertEqual(self.order._dp_get_downpayment_lines(), self.dp_goods)

        # Marchandise trop déduite : la ligne jamais facturée n'absorbe rien
        self.ruban.qty_delivered = 400
        inv1 = self._invoice()
        self._edit(inv1, self.dp_goods, 2400.0)
        inv1.action_post()
        amounts = self.order._dp_compute_prorata_amounts(final=True)
        # Cumul facturé 6 880 + 1 200,19 de fret proposé = 8 080,19 sur 29 648,19
        self.assertEqual(list(amounts), self.dp_goods.ids)
        self.assertAlmostEqual(amounts[self.dp_goods.id], 2325.93 - 2400.0, 2)

    def test_credit_note_and_reversed_down_payment(self):
        self.ruban.qty_delivered = 400
        invoice = self._invoice()
        deducted = self.dp_goods._dp_get_deducted_amount()
        self.assertGreater(deducted, 0.0)
        invoice.action_post()
        invoice._reverse_moves(cancel=True)
        self.assertAlmostEqual(self.dp_goods._dp_get_deducted_amount(), 0.0, 2)
        # Avoir sur la facture d'acompte : l'acompte tombe à 0, rien n'est « déduit »
        refund = self.dp_invoice._reverse_moves()
        refund.action_post()
        self.assertAlmostEqual(self.dp_goods.price_unit, 0.0, 2)
        self.assertAlmostEqual(self.dp_goods._dp_get_deducted_amount(), 0.0, 2)

    def test_repair(self):
        invoices = self._invoice_until_last()
        before = [(l.id, l.name, l.quantity, l.price_unit) for l in invoices.invoice_line_ids]
        lines = self.dp_goods + self.dp_freight
        lines.write({"price_unit": 0.0, "name": "Acompte"})
        self.order._dp_repair_downpayment_lines()
        self.assertAlmostEqual(self.dp_goods.price_unit, 8534.4, 2)
        self.assertAlmostEqual(self.dp_freight.price_unit, 360.057, 3)
        for line in lines:
            self._assert_reference(line)
        self.assertEqual(
            before, [(l.id, l.name, l.quantity, l.price_unit) for l in invoices.invoice_line_ids])
