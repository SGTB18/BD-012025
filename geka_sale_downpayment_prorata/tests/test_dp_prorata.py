from odoo import Command
from odoo.exceptions import UserError
from odoo.tests import tagged

from odoo.addons.sale.tests.common import TestSaleCommon


@tagged("-at_install", "post_install")
class TestDownPaymentProrata(TestSaleCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.tax = cls.company_data["default_tax_sale"]
        product = cls.company_data["product_delivery_no"]
        cls.order = cls.env["sale.order"].create({
            "partner_id": cls.partner_a.id,
            "order_line": [
                Command.create({"product_id": product.id, "product_uom_qty": 10,
                                "price_unit": 100.0, "tax_ids": [Command.set(cls.tax.ids)]}),
                Command.create({"product_id": product.id, "product_uom_qty": 10,
                                "price_unit": 100.0, "tax_ids": [Command.set(cls.tax.ids)]}),
            ],
        })
        cls.order.action_confirm()
        cls.line_a, cls.line_b = cls.order.order_line
        # Acompte de 30 %
        cls._wizard(cls.order, advance_payment_method="percentage", amount=30).create_invoices()
        cls.order.invoice_ids.action_post()
        cls.dp_line = cls.order._dp_get_downpayment_lines()
        cls.dp_total = cls.dp_line.price_unit  # 600 HT

    @classmethod
    def _wizard(cls, order, **vals):
        ctx = {"active_model": "sale.order", "active_ids": order.ids, "active_id": order.id}
        return cls.env["sale.advance.payment.inv"].with_context(**ctx).create(
            {"advance_payment_method": "delivered", **vals})

    def _invoice(self, choice=None):
        """Clique sur « Facture normale » ; répond à la question si elle est posée."""
        before = self.order.invoice_ids
        action = self._wizard(self.order).create_invoices()
        if action.get("res_model") == "sale.dp.deduction.choice":
            self.assertTrue(choice, "La question ne devait pas être posée")
            wizard = self.env["sale.dp.deduction.choice"].browse(action["res_id"])
            getattr(wizard, f"action_{choice}")()
        else:
            self.assertFalse(choice, "La question aurait dû être posée")
        invoice = self.order.invoice_ids - before
        self.assertEqual(len(invoice), 1)
        return invoice

    def _dp_invoice_line(self, invoice):
        line = invoice.invoice_line_ids.filtered(
            lambda l: l.is_downpayment and l.display_type == "product"
        )
        self.assertEqual(len(line), 1)
        return line

    def _dp_deduction(self, invoice):
        sign = 1 if invoice.move_type == "out_invoice" else -1
        return sign * sum(
            -l.quantity * l.price_unit
            for l in invoice.invoice_line_ids
            if l.is_downpayment and l.display_type == "product"
        )

    def test_proportional_flow(self):
        self.assertAlmostEqual(self.dp_total, 600.0)
        # Livraison 1 : 5 A -> 500 / 2000 = 25 % -> 150
        self.line_a.qty_delivered = 5
        inv1 = self._invoice(choice="proportional")
        self.assertEqual(self.order.dp_deduction_mode, "proportional")
        self.assertAlmostEqual(self._dp_deduction(inv1), 150.0)
        self.assertAlmostEqual(inv1.amount_untaxed, 350.0)
        # TVA de la ligne d'acompte cohérente avec le prorata
        self.assertAlmostEqual(inv1.amount_tax, 350.0 * self.tax.amount / 100)
        # Présentation standard Odoo : quantité -1, prix positif, libellé sans pourcentage
        dp_inv_line = self._dp_invoice_line(inv1)
        self.assertEqual(dp_inv_line.quantity, -1.0)
        self.assertAlmostEqual(dp_inv_line.price_unit, 150.0)
        self.assertAlmostEqual(dp_inv_line.price_subtotal, -150.0)
        self.assertNotIn("déduction proportionnelle", dp_inv_line.name)
        inv1.action_post()
        # La validation ne doit pas modifier le montant de l'acompte sur la commande
        self.assertAlmostEqual(self.dp_line.price_unit, 600.0)
        self.assertEqual(self.dp_line.qty_invoiced, 1.0)

        # Livraison 2 : A complet + 3 B -> 1300 / 2000 = 65 % -> 390 - 150 = 240
        self.line_a.qty_delivered = 10
        self.line_b.qty_delivered = 3
        inv2 = self._invoice()  # le choix est mémorisé, plus de question
        self.assertAlmostEqual(self._dp_deduction(inv2), 240.0)
        inv2.action_post()

        # Avoir sur la facture 2 : les 240 redeviennent disponibles
        reversal = inv2._reverse_moves(cancel=True)
        self.assertEqual(reversal.state, "posted")
        self.assertAlmostEqual(self.dp_line._dp_get_deducted_amount(), 150.0)

        # Solde : tout livré -> reste exact 450
        self.line_b.qty_delivered = 10
        inv3 = self._invoice()
        self.assertAlmostEqual(self._dp_deduction(inv3), 450.0)
        self.assertEqual(self._dp_invoice_line(inv3).quantity, -1.0)
        self.assertAlmostEqual(self._dp_invoice_line(inv3).price_unit, 450.0)
        inv3.action_post()
        self.assertAlmostEqual(self.dp_line.price_unit, 600.0)
        self.assertAlmostEqual(self.dp_line._dp_get_remaining_amount(), 0.0)
        self.assertEqual(self.order.invoice_status, "invoiced")

    def test_rounding_last_invoice(self):
        # 3 factures (1/7, 4/7, 7/7) : la dernière absorbe l'arrondi
        self.line_a.product_uom_qty = 7
        self.line_b.product_uom_qty = 0
        dp_total = self.dp_total
        total = 0.0
        for qty, choice in ((1, "proportional"), (4, None), (7, None)):
            self.line_a.qty_delivered = qty
            inv = self._invoice(choice=choice)
            total += self._dp_deduction(inv)
            inv.action_post()
        self.assertAlmostEqual(total, dp_total)
        self.assertAlmostEqual(self.dp_line._dp_get_remaining_amount(), 0.0)

    def _assert_tax_data_consistent(self, inv_line):
        """Odoo ne garde les montants de TVA de la facture d'acompte que si la
        quantité et le prix mémorisés correspondent à ceux de la ligne."""
        data = inv_line.extra_tax_data or {}
        if "quantity" in data:
            self.assertAlmostEqual(data["quantity"], inv_line.quantity)
        if "price_unit" in data:
            self.assertAlmostEqual(data["price_unit"], inv_line.price_unit)

    def test_standard_mode(self):
        self.line_a.qty_delivered = 5
        inv = self._invoice(choice="standard")
        self.assertEqual(self.order.dp_deduction_mode, "standard")
        # Standard Odoo : tout l'acompte sur la 1re facture (qui devient un avoir)
        self.assertAlmostEqual(self._dp_deduction(inv), 600.0)
        self.assertEqual(inv.move_type, "out_refund")
        # Avoir (standard Odoo) : quantités inversées, l'acompte passe en 1 x 600
        dp_inv_line = self._dp_invoice_line(inv)
        self.assertEqual(dp_inv_line.quantity, 1.0)
        self.assertAlmostEqual(dp_inv_line.price_unit, 600.0)
        self._assert_tax_data_consistent(dp_inv_line)
        self.assertAlmostEqual(inv.amount_untaxed, 100.0)
        self.assertAlmostEqual(inv.amount_tax, 100.0 * self.tax.amount / 100)

    def test_standard_mode_invoice(self):
        # Tout livré : facture de 2000, acompte entier déduit -> -1 x 600
        self.line_a.qty_delivered = 10
        self.line_b.qty_delivered = 10
        dp_invoice = self.order.invoice_ids
        inv = self._invoice(choice="standard")
        self.assertEqual(inv.move_type, "out_invoice")
        dp_inv_line = self._dp_invoice_line(inv)
        self.assertEqual(dp_inv_line.quantity, -1.0)
        self.assertAlmostEqual(dp_inv_line.price_unit, 600.0)
        self.assertAlmostEqual(dp_inv_line.price_subtotal, -600.0)
        self._assert_tax_data_consistent(dp_inv_line)
        self.assertAlmostEqual(inv.amount_untaxed, 1400.0)
        # TVA de la déduction = TVA de la facture d'acompte
        self.assertAlmostEqual(
            inv.amount_tax, 2000.0 * self.tax.amount / 100 - dp_invoice.amount_tax
        )
        inv.action_post()
        self.assertAlmostEqual(self.dp_line.price_unit, 600.0)
        self.assertAlmostEqual(self.dp_line._dp_get_remaining_amount(), 0.0)
        self.assertEqual(self.order.invoice_status, "invoiced")

    def test_standard_mode_keeps_dp_tax_amounts(self):
        # Odoo mémorise sur la ligne d'acompte de la commande les montants de TVA
        # exacts de l'acompte. La déduction (-1 x prix) doit les reprendre tels quels.
        data = dict(self.dp_line.extra_tax_data or {})
        self.assertTrue(data.get("manual_tax_amounts"), "TVA de l'acompte non mémorisée")
        manual = {
            tax_id: dict(amounts, tax_amount=amounts["tax_amount"] + 0.03,
                         tax_amount_currency=amounts["tax_amount_currency"] + 0.03)
            for tax_id, amounts in data["manual_tax_amounts"].items()
        }
        self.dp_line.extra_tax_data = dict(data, manual_tax_amounts=manual)
        memorised_tax = sum(a["tax_amount"] for a in manual.values())
        self.line_a.qty_delivered = 10
        self.line_b.qty_delivered = 10
        inv = self._invoice(choice="standard")
        self.assertEqual(self._dp_invoice_line(inv).quantity, -1.0)
        self.assertAlmostEqual(
            inv.amount_tax, 2000.0 * self.tax.amount / 100 - memorised_tax
        )

    def test_only_manager_can_change_mode(self):
        self.order.dp_deduction_mode = "proportional"
        salesman = self.company_data["default_user_salesman"]
        with self.assertRaises(UserError):
            self.order.with_user(salesman).write({"dp_deduction_mode": "standard"})
        manager = self.env.user  # admin de test, responsable facturation
        self.order.with_user(manager).write({"dp_deduction_mode": "standard"})
        self.assertEqual(self.order.dp_deduction_mode, "standard")
