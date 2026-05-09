from odoo import _, api, fields, models

class StockInventoryAdjustmentCount(models.Model):
    _name = 'stock.inventory.adjustment.count'
    _inherit = 'adjustment.line'
    _description = 'Adjustment Count List'

    categ_id = fields.Many2one('product.category', string='Product Category', related='product_id.categ_id', store=True, index=True, readonly=True)
    generated = fields.Boolean('Generated')

class StockInventoryAdjustmentDifferent(models.Model):
    _name = 'stock.inventory.adjustment.different'
    _inherit = 'adjustment.line'
    _description = 'Adjustment Different List'

    count_id = fields.Many2one('stock.inventory.adjustment.count', string='Counting', ondelete='cascade', index=True)
