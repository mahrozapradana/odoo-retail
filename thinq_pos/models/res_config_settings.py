from odoo import _, api, fields, models

class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    pos_restrict_price_control_product = fields.Boolean(related='pos_config_id.pos_restrict_price_control_product', readonly=False)