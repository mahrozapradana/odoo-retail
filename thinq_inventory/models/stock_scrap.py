from odoo import api, fields, models

class StockScrap(models.Model):
    _inherit = 'stock.scrap'

    should_replenish = fields.Boolean(default=True)

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            vals['should_replenish'] = True
        return super().create(vals_list)

    def write(self, vals):
        if vals.get('should_replenish') is False:
            vals = dict(vals, should_replenish=True)
        return super().write(vals)

    def action_confirm_scrap(self):
        """
        Confirms the scrap order directly w/o any approval process 
        intended tobe called -> stock.scrap form 
        """
        self.ensure_one()
        self.write({'should_replenish': True})
        # panggil 'validate' nya untuk confirm scrap
        return self.action_validate()
