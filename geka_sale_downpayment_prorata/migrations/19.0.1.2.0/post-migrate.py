from odoo import SUPERUSER_ID, api

# Commandes dont l'acompte a été faussé par la version 19.0.1.1.0.
ORDERS = ("S01133", "S01135", "S01201", "S01208")


def migrate(cr, version):
    env = api.Environment(cr, SUPERUSER_ID, {})
    env["sale.order"].search([("name", "in", ORDERS)])._dp_repair_downpayment_lines()
