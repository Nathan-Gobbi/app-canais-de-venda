# Copyright 2026 Nathan Gobbi
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    ml_marketplace_ids = fields.Many2many(
        related="company_id.ml_marketplace_ids", readonly=False
    )
    ml_mercado_livre_id = fields.Many2one(
        "ml.marketplace",
        default=lambda self: self.env.ref("ml_sales_profit.marketplace_mercado_livre"),
    )
    ml_tax_rate = fields.Float(related="company_id.ml_tax_rate", readonly=False)
