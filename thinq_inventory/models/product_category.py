from odoo import fields, models


class ProductCategory(models.Model):
    _inherit = "product.category"

    active = fields.Boolean(
        string="Active",
        default=True,
        help="Uncheck this field to archive the product category without deleting it.",
    )
