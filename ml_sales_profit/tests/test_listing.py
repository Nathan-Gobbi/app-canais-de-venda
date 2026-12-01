# Copyright 2026 Nathan Gobbi
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from psycopg2 import IntegrityError

from odoo import Command
from odoo.exceptions import ValidationError
from odoo.tools import mute_logger

from .common import MlSalesProfitCase


class TestListing(MlSalesProfitCase):
    def test_profit(self):
        # Same formulas as the spreadsheet: tax = price * 6%,
        # profit = net amount - (cost + tax + packaging)
        self.assertAlmostEqual(self.premium.tax_amount, 12.0)
        self.assertAlmostEqual(self.premium.net_profit, 37.9)
        self.assertAlmostEqual(self.premium.profit_percent, 18.95)

    def test_profit_follows_cost_and_tax_rate(self):
        self.product.standard_price = 120
        self.assertAlmostEqual(self.premium.net_profit, 17.9)
        self.product.ml_tax_rate = 10.0
        self.assertEqual(self.company.ml_tax_rate, 10.0)
        self.assertAlmostEqual(self.premium.tax_amount, 20.0)
        self.assertAlmostEqual(self.premium.net_profit, 9.9)

    def test_zero_price(self):
        self.premium.write({"price": 0.0, "net_amount": 0.0})
        self.assertEqual(self.premium.profit_percent, 0.0)
        self.assertAlmostEqual(self.premium.net_profit, -100.1)

    def test_one_listing_per_type(self):
        with mute_logger("odoo.sql_db"), self.assertRaises(IntegrityError):
            self.env["ml.listing"].create(
                {"product_tmpl_id": self.product.id, "listing_type": "premium"}
            )

    def test_manual_listings_share_sku_across_enabled_marketplaces(self):
        direct_sales = self.env.ref("ml_sales_profit.marketplace_direct_sales")
        other_marketplace = (
            self.env["ml.marketplace"].sudo().create({"name": "Other shop"})
        )
        listing_model = self.env["ml.listing"]
        values = {
            "product_tmpl_id": self.product.id,
            "marketplace_id": direct_sales.id,
        }
        with self.assertRaises(ValidationError), self.cr.savepoint():
            listing_model.create(values)

        self.company.ml_marketplace_ids = [
            Command.link(direct_sales.id),
            Command.link(other_marketplace.id),
        ]
        direct, other = listing_model.create(
            [values, dict(values, marketplace_id=other_marketplace.id)]
        )
        self.assertEqual(direct.default_code, self.premium.default_code)
        self.assertEqual(other.default_code, direct.default_code)
        self.assertEqual(direct.listing_type, "manual")
        self.assertEqual(other.listing_type, "manual")
        self.assertIn(direct, self.product.ml_listing_ids)
        self.assertIn(other, self.product.ml_listing_ids)

    def test_same_product_can_have_unit_and_pair_listings(self):
        pair = self.env["ml.listing"].create(
            {
                "product_tmpl_id": self.product.id,
                "default_code": "TST001_2",
                "units_per_sale": 2,
                "listing_type": "premium",
                "price": 350,
                "net_amount": 290,
                "packaging_cost": 0.2,
            }
        )
        self.assertEqual(pair.listing_cost, 200)
        self.assertAlmostEqual(pair.net_profit, 68.8)
        self.assertIn("TST001_2", pair.display_name)

    def test_units_per_sale_must_be_positive(self):
        with self.assertRaises(ValidationError):
            self.env["ml.listing"].create(
                {
                    "product_tmpl_id": self.product.id,
                    "default_code": "TST001_INVALID",
                    "units_per_sale": 0,
                }
            )

    def test_kit_cost_comes_from_components_without_changing_stock(self):
        component_a = self.env["product.template"].create(
            {"name": "Component A", "default_code": "COMP-A", "standard_price": 30}
        )
        component_b = self.env["product.template"].create(
            {"name": "Component B", "default_code": "COMP-B", "standard_price": 20}
        )
        kit = self.env["product.template"].create(
            {
                "name": "Component Kit",
                "default_code": "KIT-AB",
                "standard_price": 999,
                "ml_stock_qty": -3,
            }
        )
        listing = self.env["ml.listing"].create(
            {
                "product_tmpl_id": kit.id,
                "listing_type": "premium",
                "price": 130,
                "net_amount": 100,
            }
        )
        self.env["ml.product.component"].create(
            [
                {
                    "product_tmpl_id": kit.id,
                    "component_product_tmpl_id": component_a.id,
                    "quantity": 1,
                },
                {
                    "product_tmpl_id": kit.id,
                    "component_product_tmpl_id": component_b.id,
                    "quantity": 2,
                },
            ]
        )
        self.assertTrue(kit.ml_is_kit)
        self.assertEqual(kit.ml_stock_qty, -3)
        self.assertEqual(listing.listing_cost, 70)
        self.assertAlmostEqual(listing.net_profit, 22.2)

    def test_kit_component_rules(self):
        component = self.env["product.template"].create(
            {"name": "Component", "default_code": "COMP-RULE"}
        )
        with self.assertRaises(ValidationError):
            self.env["ml.product.component"].create(
                {
                    "product_tmpl_id": component.id,
                    "component_product_tmpl_id": component.id,
                    "quantity": 1,
                }
            )
        with self.assertRaises(ValidationError):
            self.env["ml.product.component"].create(
                {
                    "product_tmpl_id": self.product.id,
                    "component_product_tmpl_id": component.id,
                    "quantity": 0,
                }
            )

    def test_display_name(self):
        self.assertEqual(self.classic.display_name, "[TST001] Fake Shock Kit - Classic")

    def test_product_stock(self):
        self.product.write({"ml_stock_qty": 6, "ml_min_stock_qty": 7})
        self.assertEqual(self.product.ml_stock_difference, -1)
        self.assertEqual(self.product.ml_stock_value, 600)
        self.product.standard_price = 50
        self.assertEqual(self.product.ml_stock_value, 300)

    def test_product_description_and_gallery(self):
        self.product.description = "<p>Marketplace description</p>"
        image = self.env["ml.product.image"].create(
            {
                "product_tmpl_id": self.product.id,
                "image": (
                    b"iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwC"
                    b"AAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII="
                ),
            }
        )

        self.assertEqual(self.product.description, "<p>Marketplace description</p>")
        self.assertEqual(self.product.ml_image_ids, image)

        self.product.unlink()
        self.assertFalse(image.exists())

    def test_kit_flag_can_be_enabled_before_configuring_components(self):
        product = self.env["product.template"].create(
            {"name": "New kit", "ml_is_kit": True, "ml_min_stock_qty": 10}
        )
        self.assertTrue(product.ml_is_kit)
        self.assertEqual(product.purchase_requirement_qty, 0)
        product.ml_is_kit = False
        self.assertFalse(product.ml_is_kit)
        self.assertEqual(product.purchase_requirement_qty, 10)

    def test_kit_product_tags_keep_existing_quantities(self):
        product_model = self.env["product.template"]
        kit, original, added = product_model.create(
            [{"name": name} for name in ("Kit", "Original", "Added")]
        )
        component = self.env["ml.product.component"].create(
            {
                "product_tmpl_id": kit.id,
                "component_product_tmpl_id": original.id,
                "quantity": 3,
            }
        )
        kit.ml_kit_component_product_ids = [Command.set([original.id, added.id])]
        self.assertEqual(component.quantity, 3)
        self.assertEqual(
            kit.ml_component_ids.filtered(
                lambda line: line.component_product_tmpl_id == added
            ).quantity,
            1,
        )
        self.assertNotIn(kit, product_model.search([("ml_is_kit", "=", False)]))
        self.assertIn(added, product_model.search([("ml_is_kit", "=", False)]))
