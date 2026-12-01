# Copyright 2026 Nathan Gobbi
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from odoo import _, api, fields, models
from odoo.exceptions import UserError


class MlMarketplace(models.Model):
    _name = "ml.marketplace"
    _description = "Marketplace"
    _order = "name"

    name = fields.Char(required=True, translate=True)

    _sql_constraints = [
        ("name_uniq", "unique(name)", "The marketplace name must be unique."),
    ]

    @api.ondelete(at_uninstall=False)
    def _unlink_except_mercado_livre(self):
        if self.env.ref("ml_sales_profit.marketplace_mercado_livre") in self:
            raise UserError(_("Mercado Livre is required for spreadsheet imports."))
