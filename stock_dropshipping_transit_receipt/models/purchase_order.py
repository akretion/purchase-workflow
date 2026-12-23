# Copyright 2026 Akretion
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import models


class PurchaseOrder(models.Model):
    _inherit = "purchase.order"

    def action_view_picking(self):
        # stock_dropshipping overrides this action without calling super
        if self.transit_picking_count:
            return self._get_action_view_picking(self._get_receipt_pickings())
        return super().action_view_picking()
