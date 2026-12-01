# Copyright 2026 Nathan Gobbi
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from odoo.tools.sql import column_exists


def migrate(cr, version):
    if column_exists(cr, "product_template", "ml_is_kit"):
        cr.execute(
            """
            UPDATE product_template
               SET ml_kit_enabled = TRUE
             WHERE ml_is_kit IS TRUE
               AND ml_kit_enabled IS NOT TRUE
            """
        )
