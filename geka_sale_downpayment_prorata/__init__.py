from . import models
from . import wizard


def post_init_hook(env):
    """Les commandes déjà facturées partiellement gardent le comportement standard.

    La question n'est pas posée sur ces commandes ; un responsable facturation
    peut activer la déduction proportionnelle à la main.
    """
    orders = env["sale.order"].search([("order_line.is_downpayment", "=", True)])
    in_progress = orders.filtered(
        lambda o: o.order_line.filtered(
            lambda l: not l.is_downpayment and not l.display_type
        ).invoice_lines.move_id.filtered(lambda m: m.state != "cancel")
    )
    in_progress.write({"dp_deduction_mode": "standard"})
