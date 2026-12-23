# Copyright 2026 Akretion
# @author Guillaume MASSON <guillaume.masson@akretion.com>
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import api, fields, models


class PurchaseOrder(models.Model):
    _inherit = "purchase.order"

    picking_type_id = fields.Many2one(
        default=None,
        compute="_compute_picking_type_id",
        store=True,
        readonly=False,
        precompute=True,
    )
    transit_picking_count = fields.Integer(compute="_compute_transit_picking_count")

    @api.depends("partner_id", "incoterm_id")
    def _compute_picking_type_id(self):
        for order in self:
            order.picking_type_id = order._get_receipt_picking_type(
                order.picking_type_id or order._get_picking_type(order.company_id.id)
            )

    @api.depends("order_line.move_ids.picking_id")
    def _compute_transit_picking_count(self):
        for order in self:
            order.transit_picking_count = len(order._get_transit_pickings())

    @api.depends(
        "order_line.move_ids.move_dest_ids.picking_id",
        "order_line.move_ids.move_dest_ids.returned_move_ids.picking_id",
        "order_line.move_ids.move_dest_ids.returned_move_ids"
        ".returned_move_ids.picking_id",
    )
    def _compute_incoming_picking_count(self):
        res = super()._compute_incoming_picking_count()
        for order in self.filtered("transit_picking_count"):
            order.incoming_picking_count = len(order._get_receipt_pickings())
        return res

    @api.depends("order_line.move_ids.move_dest_ids.picking_id.state")
    def _compute_is_shipped(self):
        res = super()._compute_is_shipped()
        for order in self.filtered(lambda o: o.is_shipped and o.transit_picking_count):
            order.is_shipped = all(
                picking.state in ("done", "cancel")
                for picking in order._get_receipt_pickings()
            )
        return res

    @api.depends("order_line.move_ids.move_dest_ids.picking_id.date_done")
    def _compute_effective_date(self):
        res = super()._compute_effective_date()
        for order in self.filtered("transit_picking_count"):
            pickings = order._get_receipt_pickings().filtered(
                lambda picking: picking.state == "done"
                and picking.location_dest_id.usage == "internal"
                and picking.date_done
            )
            order.effective_date = min(pickings.mapped("date_done"), default=False)
        return res

    @api.depends("order_line.move_ids.move_dest_ids.picking_id.state")
    def _compute_receipt_status(self):
        res = super()._compute_receipt_status()
        for order in self.filtered(
            lambda o: o.receipt_status and o.transit_picking_count
        ):
            states = set(order._get_receipt_pickings().mapped("state")) - {"cancel"}
            if "done" not in states:
                order.receipt_status = "pending"
            elif states != {"done"}:
                order.receipt_status = "partial"
        return res

    def _get_receipt_picking_type(self, picking_type):
        self.ensure_one()
        if picking_type._is_dropship():
            return picking_type
        warehouse = picking_type.warehouse_id
        if self._requires_transit_receipt():
            return warehouse.transit_in_type_id or picking_type
        if picking_type == warehouse.transit_in_type_id:
            return warehouse.in_type_id
        return picking_type

    def _requires_transit_receipt(self):
        self.ensure_one()
        return self.incoterm_id.transit_receipt

    def _is_transit_purchase(self):
        self.ensure_one()
        return (
            self.picking_type_id == self.picking_type_id.warehouse_id.transit_in_type_id
        )

    def _get_transit_pickings(self):
        return self.order_line.move_ids._get_incoming_transit_moves().picking_id

    def _get_receipt_pickings(self):
        transit_moves = self.order_line.move_ids._get_incoming_transit_moves()
        moves = self.order_line.move_ids | transit_moves._get_physical_receipt_moves()
        return (moves - transit_moves).picking_id - transit_moves.picking_id

    def action_view_picking(self):
        if not self.transit_picking_count:
            return super().action_view_picking()
        return self._get_action_view_picking(self._get_receipt_pickings())

    def action_view_transit_picking(self):
        return self._get_action_view_picking(self._get_transit_pickings())
