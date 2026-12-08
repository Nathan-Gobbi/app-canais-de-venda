# Copyright 2026 Nathan Gobbi
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from odoo import _, api, fields, models
from odoo.exceptions import ValidationError

PRODUCT_SUPPLIER_DOMAIN = [
    "|",
    ("ml_registration_type_id.ml_registration_kind", "=", "supplier"),
    "&",
    ("is_product_supplier", "=", True),
    "|",
    ("ml_registration_type_id", "=", False),
    ("ml_registration_type_id.ml_registration_kind", "=", False),
]


class ResPartnerCategory(models.Model):
    _inherit = "res.partner.category"

    ml_registration_code = fields.Char(string="Code")
    # Preserve registration types and purchasing eligibility set before codes.
    ml_registration_kind = fields.Selection(
        [("supplier", "Supplier"), ("customer", "Customer"), ("other", "Other")],
        string="Classification",
    )


class ResPartner(models.Model):
    _inherit = "res.partner"

    is_product_supplier = fields.Boolean(
        string="Product Supplier",
        help="Enable this option to make the contact available as a product supplier.",
    )
    ml_registration_type_id = fields.Many2one(
        "res.partner.category", string="Registration Type", ondelete="restrict"
    )

    @api.model_create_multi
    def create(self, vals_list):
        partners = super().create(vals_list)
        partners._check_registration_type()
        return partners

    def write(self, vals):
        result = super().write(vals)
        self._check_registration_type()
        return result

    def _check_registration_type(self):
        if not self.env.context.get("ml_require_registration_type"):
            return
        for partner in self:
            registration_type = partner.ml_registration_type_id
            if not (
                registration_type.ml_registration_code
                or registration_type.ml_registration_kind
            ):
                raise ValidationError(_("Select a registration type."))
