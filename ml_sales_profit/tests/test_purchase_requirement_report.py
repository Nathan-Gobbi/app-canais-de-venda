# Copyright 2026 Nathan Gobbi
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from lxml import html

from odoo.exceptions import UserError, ValidationError

from ..models.res_partner import PRODUCT_SUPPLIER_DOMAIN
from .common import MlSalesProfitCase


class TestPurchaseRequirementOrder(MlSalesProfitCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.supplier = cls.env["res.partner"].create(
            {"name": "Supplier A", "is_product_supplier": True}
        )
        cls.product.write(
            {
                "ml_stock_qty": 3,
                "ml_min_stock_qty": 8,
                "preferred_supplier_id": cls.supplier.id,
                "standard_price": 12,
            }
        )

    def _create_order(self, supplier=None):
        wizard = self.env["purchase.requirement.order.create.wizard"].create(
            {"supplier_id": supplier.id if supplier else False}
        )
        action = wizard.action_create_order()
        return self.env["purchase.requirement.order"].browse(action["res_id"])

    def test_quantity_to_purchase(self):
        self.assertEqual(self.product.purchase_requirement_qty, 5)
        self.product.ml_stock_qty = 10
        self.assertEqual(self.product.purchase_requirement_qty, 0)

    def test_registration_types_keep_legacy_suppliers_available(self):
        registration_types = self.env["res.partner.category"]
        supplier_type, customer_type, coded_supplier_type = registration_types.create(
            [
                {"name": "Parts supplier", "ml_registration_kind": "supplier"},
                {"name": "Retail customer", "ml_registration_code": "RETAIL"},
                {"name": "Parts supplier with code", "ml_registration_code": "PARTS"},
            ]
        )
        partners = self.env["res.partner"]
        contacts = partners.with_context(ml_require_registration_type=True)
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            contacts.create({"name": "Missing type"})
        supplier = contacts.create(
            {"name": "Classified supplier", "ml_registration_type_id": supplier_type.id}
        )
        coded_supplier = contacts.create(
            {
                "name": "New supplier",
                "ml_registration_type_id": coded_supplier_type.id,
                "is_product_supplier": True,
            }
        )
        customer = contacts.create(
            {"name": "New customer", "ml_registration_type_id": customer_type.id}
        )
        eligible = partners.search(PRODUCT_SUPPLIER_DOMAIN)
        self.assertIn(self.supplier, eligible)
        self.assertIn(supplier, eligible)
        self.assertIn(coded_supplier, eligible)
        self.assertNotIn(customer, eligible)

    def test_draft_print_uses_fixed_four_column_report(self):
        self.product.ml_manufacturer_code = "803-00-1"
        order = self._create_order(self.supplier).with_context(lang="en_US")
        report = self.env.ref(
            "ml_sales_profit.action_purchase_requirement_draft_report"
        ).with_context(lang="en_US")

        action = order.action_print()
        self.assertEqual(action["report_name"], report.report_name)
        self.assertEqual(order.state, "draft")

        rendered, _report_type = report._render_qweb_html(report.report_name, order.ids)
        page = html.fromstring(rendered)
        self.assertEqual(
            page.xpath("//table/thead/tr/th/text()"),
            ["SKU", "Product Name", "Code", "Order Quantity"],
        )
        self.assertEqual(
            [cell.text_content().strip() for cell in page.xpath("//table/tbody/tr/td")],
            [self.product.default_code, self.product.name, "803-00-1", "5"],
        )

    def test_supplier_order_loads_only_required_products(self):
        ignored = self.env["product.template"].create(
            {
                "name": "Enough Stock",
                "ml_stock_qty": 5,
                "ml_min_stock_qty": 5,
                "preferred_supplier_id": self.supplier.id,
            }
        )
        order = self._create_order(self.supplier)
        self.assertEqual(order.supplier_id, self.supplier)
        self.assertEqual(order.line_ids.product_id, self.product)
        self.assertNotIn(ignored, order.line_ids.product_id)
        self.assertEqual(order.line_ids.quantity, 5)
        self.assertEqual(order.amount_total, 60)

    def test_pair_sale_increases_purchase_need_on_base_product(self):
        self.env["ml.sale.line"].create(
            {
                "company_id": self.company.id,
                "product_tmpl_id": self.product.id,
                "units": 1,
                "stock_units": 2,
            }
        )
        self.assertEqual(self.product.ml_stock_qty, 1)
        self.assertEqual(self.product.purchase_requirement_qty, 7)
        order = self._create_order(self.supplier)
        self.assertEqual(len(order.line_ids), 1)
        self.assertEqual(order.line_ids.product_id, self.product)
        self.assertEqual(order.line_ids.quantity, 7)

    def test_order_without_supplier_starts_empty_and_is_editable(self):
        order = self._create_order()
        self.assertFalse(order.supplier_id)
        self.assertFalse(order.line_ids)
        line = self.env["purchase.requirement.order.line"].create(
            {"order_id": order.id, "product_id": self.product.id, "quantity": 2}
        )
        self.assertEqual(line.current_stock_qty, 3)
        self.assertEqual(line.unit_cost, 12)
        line.quantity = 3
        self.assertEqual(order.amount_total, 36)
        line.unlink()
        self.assertFalse(order.line_ids)

    def test_progress_allows_quantity_and_cost_and_updates_stock_once(self):
        order = self._create_order(self.supplier)
        order.line_ids.quantity = 2
        order.action_start()
        self.assertEqual(order.state, "progress")
        action = order.action_print()
        self.assertTrue(action)
        report = self.env.ref("ml_sales_profit.action_purchase_requirement_report")
        html, _report_type = report._render_qweb_html(report.report_name, order.ids)
        self.assertIn(b"Supplier A", html)
        self.assertIn(b"Fake Shock Kit", html)
        order.line_ids.write({"quantity": 3, "unit_cost": 9})
        self.assertEqual(order.amount_total, 27)
        with self.assertRaises(UserError):
            order.line_ids.current_stock_qty = 4
        with self.assertRaises(UserError):
            order.line_ids.unlink()
        order.action_done()
        self.assertEqual(order.state, "done")
        self.assertEqual(self.product.ml_stock_qty, 6)
        self.assertEqual(self.product.standard_price, 10.5)
        with self.assertRaises(UserError):
            order.line_ids.quantity = 4
        with self.assertRaises(UserError):
            order.action_done()
        with self.assertRaises(UserError):
            order.unlink()
        self.assertEqual(self.product.ml_stock_qty, 6)
        self.assertEqual(self.product.standard_price, 10.5)

    def test_draft_cost_and_progress_deletion_do_not_update_product(self):
        order = self._create_order(self.supplier)
        line = order.line_ids
        line.unit_cost = 9
        self.assertEqual(line.subtotal, 45)
        self.assertEqual(order.amount_total, 45)

        order.action_start()
        order.unlink()

        self.assertFalse(order.exists())
        self.assertFalse(line.exists())
        self.assertEqual(self.product.ml_stock_qty, 3)
        self.assertEqual(self.product.standard_price, 12)

    def test_completion_uses_weighted_average_cost(self):
        self.product.write(
            {
                "ml_stock_qty": 10,
                "ml_min_stock_qty": 20,
                "standard_price": 5,
            }
        )
        order = self._create_order(self.supplier)
        order.action_start()
        order.line_ids.write({"quantity": 10, "unit_cost": 4.5})

        order.action_done()

        self.assertEqual(self.product.ml_stock_qty, 20)
        self.assertEqual(self.product.standard_price, 4.75)

    def test_empty_order_cannot_start(self):
        order = self._create_order()
        with self.assertRaises(UserError):
            order.action_start()
