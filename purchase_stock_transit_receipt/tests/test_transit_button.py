# Copyright 2026 Akretion
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).


from .common import TransitReceiptCommon


class TestTransitButton(TransitReceiptCommon):
    def _action_pickings(self, action):
        return self.env[action["res_model"]].search(action["domain"])

    def _return(self, picking, quantity):
        wizard = (
            self.env["stock.return.picking"]
            .with_context(active_id=picking.id, active_model="stock.picking")
            .create({})
        )
        wizard.product_return_moves.quantity = quantity
        return_picking = self.env["stock.picking"].browse(
            wizard.action_create_returns()["res_id"]
        )
        self._validate(return_picking)
        return return_picking

    def test_one_picking_per_button(self):
        purchase = self._create_purchase()
        transit_receipt = purchase.picking_ids
        self.assertEqual(purchase.transit_picking_count, 1)
        self.assertEqual(purchase.incoming_picking_count, 0)
        self._validate(transit_receipt)
        physical_receipt = self._next_picking(transit_receipt)
        self.assertEqual(purchase.transit_picking_count, 1)
        self.assertEqual(purchase.incoming_picking_count, 1)
        transit_action = purchase.action_view_transit_picking()
        self.assertEqual(transit_action["res_id"], transit_receipt.id)
        self.assertEqual(transit_action["views"][0][1], "form")
        receipt_action = purchase.action_view_picking()
        self.assertEqual(receipt_action["res_id"], physical_receipt.id)
        self.assertEqual(receipt_action["views"][0][1], "form")

    def test_backorders(self):
        purchase = self._create_purchase()
        transit_receipt = purchase.picking_ids
        self._validate(transit_receipt, quantity=3)
        transit_receipts = transit_receipt | transit_receipt.backorder_ids
        physical_receipt = self._next_picking(transit_receipt)
        self._validate(physical_receipt, quantity=2)
        physical_receipts = physical_receipt | physical_receipt.backorder_ids
        self.assertEqual(len(transit_receipts), 2)
        self.assertEqual(len(physical_receipts), 2)
        self.assertEqual(purchase.transit_picking_count, 2)
        self.assertEqual(purchase.incoming_picking_count, 2)
        self.assertEqual(
            self._action_pickings(purchase.action_view_transit_picking()),
            transit_receipts,
        )
        self.assertEqual(
            self._action_pickings(purchase.action_view_picking()), physical_receipts
        )

    def test_return_physical_receipt(self):
        purchase = self._create_purchase()
        transit_receipt = purchase.picking_ids
        self._validate(transit_receipt)
        physical_receipt = self._next_picking(transit_receipt)
        self._validate(physical_receipt)
        return_picking = self._return(physical_receipt, 2)
        self.assertEqual(purchase.transit_picking_count, 1)
        self.assertEqual(purchase.incoming_picking_count, 2)
        self.assertEqual(
            self._action_pickings(purchase.action_view_picking()),
            physical_receipt | return_picking,
        )
        self.assertEqual(purchase.effective_date, physical_receipt.date_done)

    def test_return_transit_receipt(self):
        purchase = self._create_purchase()
        transit_receipt = purchase.picking_ids
        self._validate(transit_receipt)
        return_picking = self._return(transit_receipt, 2)
        self.assertEqual(purchase.transit_picking_count, 2)
        self.assertEqual(purchase.incoming_picking_count, 1)
        self.assertEqual(
            self._action_pickings(purchase.action_view_transit_picking()),
            transit_receipt | return_picking,
        )

    def test_received_at_physical_receipt(self):
        purchase = self._create_purchase()
        transit_receipt = purchase.picking_ids
        self.assertFalse(purchase.is_shipped)
        self.assertEqual(purchase.receipt_status, "pending")
        self._validate(transit_receipt)
        physical_receipt = self._next_picking(transit_receipt)
        self.assertFalse(purchase.is_shipped)
        self.assertFalse(purchase.effective_date)
        self.assertEqual(purchase.receipt_status, "pending")
        self._validate(physical_receipt)
        self.assertTrue(purchase.is_shipped)
        self.assertTrue(purchase.effective_date)
        self.assertEqual(purchase.effective_date, physical_receipt.date_done)
        self.assertEqual(purchase.receipt_status, "full")

    def test_partially_received_with_physical_backorder(self):
        purchase = self._create_purchase()
        transit_receipt = purchase.picking_ids
        self._validate(transit_receipt)
        physical_receipt = self._next_picking(transit_receipt)
        self._validate(physical_receipt, quantity=2)
        self.assertFalse(purchase.is_shipped)
        self.assertEqual(purchase.effective_date, physical_receipt.date_done)
        self.assertEqual(purchase.receipt_status, "partial")
        self._validate(physical_receipt.backorder_ids)
        self.assertTrue(purchase.is_shipped)
        self.assertEqual(purchase.receipt_status, "full")

    def test_partially_received_with_transit_backorder(self):
        purchase = self._create_purchase()
        transit_receipt = purchase.picking_ids
        self._validate(transit_receipt, quantity=3)
        self._validate(self._next_picking(transit_receipt))
        self.assertFalse(purchase.is_shipped)
        self.assertEqual(purchase.receipt_status, "partial")
        transit_backorder = transit_receipt.backorder_ids
        self._validate(transit_backorder)
        self.assertFalse(purchase.is_shipped)
        self.assertEqual(purchase.receipt_status, "partial")
        self._validate(self._next_picking(transit_backorder))
        self.assertTrue(purchase.is_shipped)
        self.assertEqual(purchase.receipt_status, "full")

    def test_cancelled_purchase(self):
        purchase = self._create_purchase()
        purchase.button_cancel()
        self.assertEqual(purchase.transit_picking_count, 1)
        self.assertFalse(purchase.effective_date)

    def test_two_steps(self):
        self.warehouse.reception_steps = "two_steps"
        purchase = self._create_purchase()
        transit_receipt = purchase.picking_ids
        self._validate(transit_receipt)
        physical_receipt = self._next_picking(transit_receipt)
        self._validate(physical_receipt)
        self.assertTrue(self._next_picking(physical_receipt))
        self.assertEqual(purchase.transit_picking_count, 1)
        self.assertEqual(purchase.incoming_picking_count, 1)
        self.assertEqual(purchase.action_view_picking()["res_id"], physical_receipt.id)
        self.assertTrue(purchase.is_shipped)
