# Copyright 2026 Nathan Gobbi
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from datetime import date

from odoo import Command
from odoo.exceptions import UserError

from .common import MlSalesProfitCase


class TestDirectSale(MlSalesProfitCase):
    def test_complete_discounted_sale_once(self):
        marketplace = self.env.ref("ml_sales_profit.marketplace_direct_sales")
        self.company.ml_marketplace_ids = [Command.link(marketplace.id)]
        self.product.ml_stock_qty = 10
        listing = self.env["ml.listing"].create(
            {
                "product_tmpl_id": self.product.id,
                "marketplace_id": marketplace.id,
                "price": 50,
                "units_per_sale": 2,
            }
        )
        sale = self.env["sales.channel.direct.sale"].create(
            {
                "sale_date": date(2026, 12, 15),
                "line_ids": [Command.create({"listing_id": listing.id, "quantity": 2})],
            }
        )
        sale.final_amount = 95
        self.assertFalse(sale.partner_id)
        self.assertEqual(sale.reporting_month, "12/2026")
        self.assertEqual(sale.amount_total, 100)
        self.assertEqual(sale.discount_amount, 5)
        self.assertEqual(self.product.ml_stock_qty, 10)

        sale.action_complete()
        self.assertEqual(sale.state, "done")
        self.assertEqual(sale.final_amount, 95)
        self.assertEqual(self.product.ml_stock_qty, 6)
        with self.assertRaises(UserError):
            sale.action_complete()
        self.assertEqual(self.product.ml_stock_qty, 6)

        sale.action_cancel()
        self.assertEqual(sale.state, "cancelled")
        self.assertEqual(self.product.ml_stock_qty, 10)
        sale.action_cancel()
        self.assertEqual(self.product.ml_stock_qty, 10)

    def test_cancel_pending_sale_keeps_history_without_changing_stock(self):
        sale = self.env["sales.channel.direct.sale"].create({})
        stock = self.product.ml_stock_qty

        sale.action_cancel()

        self.assertEqual(sale.state, "cancelled")
        self.assertEqual(self.product.ml_stock_qty, stock)
        with self.assertRaises(UserError):
            sale.unlink()

    def test_cancel_completed_kit_uses_original_consumption(self):
        marketplace = self.env.ref("ml_sales_profit.marketplace_direct_sales")
        self.company.ml_marketplace_ids = [Command.link(marketplace.id)]
        component = self.env["product.template"].create(
            {"name": "Component", "default_code": "DIRECT-COMP", "ml_stock_qty": 10}
        )
        kit_component = self.env["ml.product.component"].create(
            {
                "product_tmpl_id": self.product.id,
                "component_product_tmpl_id": component.id,
                "quantity": 2,
            }
        )
        listing = self.env["ml.listing"].create(
            {"product_tmpl_id": self.product.id, "marketplace_id": marketplace.id}
        )
        sale = self.env["sales.channel.direct.sale"].create(
            {"line_ids": [Command.create({"listing_id": listing.id, "quantity": 2})]}
        )

        sale.action_complete()
        self.assertEqual(component.ml_stock_qty, 6)
        kit_component.quantity = 3
        listing.units_per_sale = 2
        sale.action_cancel()
        self.assertEqual(component.ml_stock_qty, 10)
