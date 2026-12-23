# Copyright 2026 Akretion
# @author Guillaume MASSON <guillaume.masson@akretion.com>
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import api, fields, models


class PurchaseOrderLine(models.Model):
    _inherit = "purchase.order.line"

    @api.depends(
        "move_ids.move_dest_ids.state",
        "move_ids.move_dest_ids.quantity",
        "move_ids.move_dest_ids.returned_move_ids.state",
        "move_ids.move_dest_ids.returned_move_ids.quantity",
        "move_ids.move_dest_ids.returned_move_ids.returned_move_ids.state",
        "move_ids.move_dest_ids.returned_move_ids.returned_move_ids.quantity",
    )
    def _compute_qty_received(self):
        return super()._compute_qty_received()

    def _get_po_line_moves(self):
        moves = super()._get_po_line_moves()
        transit_moves = moves._get_incoming_transit_moves()
        if not transit_moves:
            return moves
        physical_moves = transit_moves._get_physical_receipt_moves()
        if self.env.context.get("accrual_entry_date"):
            physical_moves = physical_moves.filtered(
                lambda move: fields.Date.context_today(move, move.date)
                <= self.env.context["accrual_entry_date"]
            )
        return (moves - transit_moves) | physical_moves

    def _prepare_stock_moves(self, picking):
        values_list = super()._prepare_stock_moves(picking)
        if self.order_id._is_transit_purchase():
            for values in values_list:
                values["transit_move_dest_ids"] = values.get("move_dest_ids") or False
                values["move_dest_ids"] = False
        return values_list
