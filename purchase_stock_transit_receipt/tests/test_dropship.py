# Copyright 2026 Akretion
# @author Guillaume MASSON <guillaume.masson@akretion.com>
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo.tests.common import SavepointCase, new_test_user


class TestDropship(SavepointCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env = cls.env(context=dict(cls.env.context, tracking_disable=True))
        cls.warehouse = cls.env["stock.warehouse"].create(
            {"name": "Transit Warehouse", "code": "TWH"}
        )
        cls.customer_location = cls.env.ref("stock.stock_location_customers")
        cls.dropship_type = cls.env["stock.picking.type"].create(
            {
                "name": "Dropship",
                "code": "incoming",
                "sequence_code": "DS",
                "warehouse_id": cls.warehouse.id,
                "default_location_src_id": cls.env.ref(
                    "stock.stock_location_suppliers"
                ).id,
                "default_location_dest_id": cls.customer_location.id,
            }
        )
        dropship_route = cls.env["stock.location.route"].create(
            {
                "name": "Dropship",
                "rule_ids": [
                    (
                        0,
                        0,
                        {
                            "name": "Supplier -> Customer",
                            "action": "buy",
                            "location_id": cls.customer_location.id,
                            "location_src_id": cls.env.ref(
                                "stock.stock_location_suppliers"
                            ).id,
                            "picking_type_id": cls.dropship_type.id,
                            "group_propagation_option": "propagate",
                        },
                    )
                ],
            }
        )
        cls.purchase_user = new_test_user(
            cls.env,
            login="purchase_user",
            groups="purchase.group_purchase_user,stock.group_stock_user",
        )
        cls.supplier = cls.env["res.partner"].create({"name": "Supplier"})
        cls.customer = cls.env["res.partner"].create({"name": "Customer"})
        cls.transit_incoterm = cls.env["account.incoterms"].create(
            {"name": "Transit", "code": "TT1", "transit_receipt": True}
        )
        cls.incoterm = cls.env["account.incoterms"].create(
            {"name": "No transit", "code": "TT2"}
        )
        cls.product = cls.env["product.product"].create(
            {
                "name": "Product",
                "type": "product",
                "route_ids": [(6, 0, dropship_route.ids)],
                "seller_ids": [(0, 0, {"name": cls.supplier.id, "price": 10.0})],
            }
        )

    def _create_purchase(self, incoterm):
        return (
            self.env["purchase.order"]
            .with_user(self.purchase_user)
            .create(
                {
                    "partner_id": self.supplier.id,
                    "incoterm_id": incoterm.id,
                    "picking_type_id": self.dropship_type.id,
                    "dest_address_id": self.customer.id,
                    "order_line": [
                        (0, 0, {"product_id": self.product.id, "product_qty": 1})
                    ],
                }
            )
        )

    def test_dropship_purchase_keeps_its_type(self):
        purchase = self._create_purchase(self.transit_incoterm)
        self.assertEqual(purchase.picking_type_id, self.dropship_type)
        purchase.incoterm_id = self.incoterm
        purchase.incoterm_id = self.transit_incoterm
        purchase.partner_id = self.env["res.partner"].create({"name": "Other"})
        self.assertEqual(purchase.picking_type_id, self.dropship_type)
        purchase.button_confirm()
        self.assertEqual(purchase.picking_ids.picking_type_id, self.dropship_type)
        self.assertEqual(purchase.picking_ids.location_dest_id, self.customer_location)

    def test_dropship_procurement_not_merged_into_transit_purchase(self):
        group = self.env["procurement.group"].create({"name": "Sale"})
        transit_purchase = self.env["purchase.order"].create(
            {
                "partner_id": self.supplier.id,
                "picking_type_id": self.warehouse.transit_in_type_id.id,
                "user_id": False,
                "group_id": group.id,
            }
        )
        procurement_group = self.env["procurement.group"]
        procurement_group.run(
            [
                procurement_group.Procurement(
                    self.product,
                    1.0,
                    self.product.uom_id,
                    self.customer_location,
                    group.name,
                    group.name,
                    self.env.company,
                    {
                        "group_id": group,
                        "partner_id": self.customer.id,
                        "company_id": self.env.company,
                    },
                )
            ]
        )
        self.assertFalse(transit_purchase.order_line)
        dropship_purchase = self.env["purchase.order"].search(
            [("partner_id", "=", self.supplier.id), ("id", "!=", transit_purchase.id)]
        )
        self.assertEqual(dropship_purchase.picking_type_id, self.dropship_type)
        self.assertEqual(dropship_purchase.order_line.product_id, self.product)
