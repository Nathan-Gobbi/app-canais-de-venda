# Copyright 2026 Nathan Gobbi
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from collections import defaultdict

from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError


class DirectSale(models.Model):
    _name = "sales.channel.direct.sale"
    _description = "Direct Sale"
    _inherit = ["mail.thread"]
    _order = "sale_date desc, id desc"
    _rec_name = "sale_date"

    company_id = fields.Many2one(
        "res.company", required=True, default=lambda self: self.env.company
    )
    currency_id = fields.Many2one(related="company_id.currency_id")
    partner_id = fields.Many2one("res.partner", string="Customer", ondelete="restrict")
    sale_date = fields.Date(
        required=True, default=fields.Date.context_today, index=True
    )
    reporting_month = fields.Char(compute="_compute_reporting_month", store=True)
    state = fields.Selection(
        [
            ("pending", "Pending"),
            ("done", "Completed"),
            ("cancelled", "Cancelled"),
        ],
        default="pending",
        required=True,
        readonly=True,
        tracking=True,
        copy=False,
    )
    stock_consumption = fields.Json(readonly=True, copy=False)
    direct_marketplace_id = fields.Many2one(
        "ml.marketplace", compute="_compute_direct_marketplace_id"
    )
    line_ids = fields.One2many(
        "sales.channel.direct.sale.line", "sale_id", string="Items"
    )
    amount_total = fields.Monetary(compute="_compute_amount_total", store=True)
    discount_amount = fields.Monetary(default=0)
    final_amount = fields.Monetary(
        compute="_compute_final_amount", inverse="_inverse_final_amount"
    )

    @api.depends("sale_date")
    def _compute_reporting_month(self):
        for sale in self:
            sale.reporting_month = (
                sale.sale_date.strftime("%m/%Y") if sale.sale_date else False
            )

    def _compute_direct_marketplace_id(self):
        self.direct_marketplace_id = self.env.ref(
            "ml_sales_profit.marketplace_direct_sales"
        )

    @api.depends("line_ids.subtotal")
    def _compute_amount_total(self):
        for sale in self:
            sale.amount_total = sum(sale.line_ids.mapped("subtotal"))

    @api.depends("amount_total", "discount_amount")
    def _compute_final_amount(self):
        for sale in self:
            sale.final_amount = sale.amount_total - sale.discount_amount

    def _inverse_final_amount(self):
        for sale in self:
            sale.discount_amount = sale.amount_total - sale.final_amount

    def _lock_for_update(self):
        if not self:
            return
        self.check_access("write")
        self.flush_recordset(["state"])
        self.env.cr.execute(
            "SELECT id FROM sales_channel_direct_sale "
            "WHERE id IN %s ORDER BY id FOR UPDATE",
            (tuple(self.ids),),
        )
        self.invalidate_recordset(["state", "stock_consumption"])

    def _lock_pending(self):
        self._lock_for_update()
        if any(sale.state != "pending" for sale in self):
            raise UserError(_("Only pending sales can be changed."))

    @api.model_create_multi
    def create(self, vals_list):
        return super().create(
            [
                dict(values, state="pending", stock_consumption=False)
                for values in vals_list
            ]
        )

    def write(self, values):
        if {"state", "stock_consumption"}.intersection(values):
            raise UserError(_("Use the sale actions to change its status and stock."))
        self._lock_pending()
        return super().write(values)

    @api.ondelete(at_uninstall=False)
    def _unlink_pending_only(self):
        self._lock_pending()

    def action_complete(self):
        self._lock_pending()
        totals = defaultdict(float)
        for sale in self:
            quantities = defaultdict(float)
            if sale.direct_marketplace_id not in sale.company_id.ml_marketplace_ids:
                raise UserError(_("Enable Direct Sales for this company first."))
            if not sale.line_ids:
                raise UserError(_("Add at least one item before completing the sale."))
            if not 0 <= sale.final_amount <= sale.amount_total:
                raise UserError(
                    _("The final amount must be between zero and the item total.")
                )
            sale.line_ids._check_listing()
            for line in sale.line_ids:
                for product, quantity in line.listing_id._stock_consumption(
                    line.quantity
                ):
                    quantities[str(product.id)] += quantity
                    totals[product.id] += quantity
            super(DirectSale, sale).write(
                {"state": "done", "stock_consumption": dict(quantities)}
            )
        self.env["product.template"]._adjust_sales_stock(totals, -1)
        return True

    def action_cancel(self):
        self._lock_for_update()
        sales = self.filtered(lambda sale: sale.state != "cancelled")
        if not sales:
            return True
        quantities = defaultdict(float)
        for sale in sales.filtered(lambda sale: sale.state == "done"):
            if not sale.stock_consumption:
                raise UserError(
                    _("This sale has no original stock consumption to restore.")
                )
            for product_id, quantity in sale.stock_consumption.items():
                quantities[int(product_id)] += quantity
        products = self.env["product.template"].browse(list(quantities))
        if len(products.exists()) != len(products):
            raise UserError(
                _("A product from the original stock consumption was deleted.")
            )
        products._adjust_sales_stock(quantities, 1)
        return super(DirectSale, sales).write({"state": "cancelled"})


class DirectSaleLine(models.Model):
    _name = "sales.channel.direct.sale.line"
    _description = "Direct Sale Item"

    sale_id = fields.Many2one(
        "sales.channel.direct.sale", required=True, ondelete="cascade", index=True
    )
    listing_id = fields.Many2one("ml.listing", required=True, ondelete="restrict")
    currency_id = fields.Many2one(related="sale_id.currency_id")
    quantity = fields.Integer(required=True, default=1)
    unit_price = fields.Monetary(required=True)
    subtotal = fields.Monetary(compute="_compute_subtotal", store=True)

    _sql_constraints = [
        (
            "positive_quantity",
            "CHECK(quantity > 0)",
            "Quantity must be greater than zero.",
        ),
        ("positive_price", "CHECK(unit_price >= 0)", "Unit price cannot be negative."),
    ]

    @api.depends("quantity", "unit_price")
    def _compute_subtotal(self):
        for line in self:
            line.subtotal = line.quantity * line.unit_price

    @api.onchange("listing_id")
    def _onchange_listing_id(self):
        self.unit_price = self.listing_id.price

    @api.constrains("sale_id", "listing_id")
    def _check_listing(self):
        for line in self:
            sale = line.sale_id
            if (
                line.listing_id.marketplace_id != sale.direct_marketplace_id
                or line.listing_id.company_id != sale.company_id
            ):
                raise ValidationError(
                    _("Choose a Direct Sales listing from the sale company.")
                )

    @api.model_create_multi
    def create(self, vals_list):
        self.env["sales.channel.direct.sale"].browse(
            [values["sale_id"] for values in vals_list]
        )._lock_pending()
        for values in vals_list:
            if "unit_price" not in values and values.get("listing_id"):
                values["unit_price"] = (
                    self.env["ml.listing"].browse(values["listing_id"]).price
                )
        return super().create(vals_list)

    def write(self, values):
        sales = self.sale_id
        if values.get("sale_id"):
            sales |= self.env["sales.channel.direct.sale"].browse(values["sale_id"])
        sales._lock_pending()
        return super().write(values)

    @api.ondelete(at_uninstall=False)
    def _unlink_pending_only(self):
        self.sale_id._lock_pending()
