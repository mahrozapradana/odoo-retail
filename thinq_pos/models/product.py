from odoo import api, fields, models

class ProductTemplate(models.Model):
    _inherit = 'product.template'

    unlock_pos_price = fields.Boolean(string='Unlock POS Price', tracking=True)
    is_mto_product = fields.Boolean('MTO Product', compute='_is_mto_product', store=True)

    @api.depends('route_ids')
    def _is_mto_product(self):
        for rec in self:
            mto_route = self.env.ref('stock.route_warehouse0_mto', raise_if_not_found=False)
            rec.is_mto_product = mto_route
    
class ProductProductInherit(models.Model):
    _inherit = 'product.product'

    @api.model
    def _load_pos_data_fields(self, config_id):
        fields = super()._load_pos_data_fields(config_id)
        fields += ['is_lens', 'is_frame', 'qty_available', 'unlock_pos_price', 'is_mto_product']
        return fields
