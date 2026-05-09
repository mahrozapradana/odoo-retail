from odoo import _, api, fields, models

class StockMove(models.Model):
    _inherit = 'stock.move'

    adjustment_id = fields.Many2one('stock.inventory.adjustment', string='Adjustment', related='adjustment_line_id.adjustment_id', index=True)
    adjustment_line_id = fields.Many2one('stock.inventory.adjustment.count', string='Adjustment Line', index=True)

class StockMoveLine(models.Model):
    _inherit = 'stock.move.line'

    adjustment_id = fields.Many2one('stock.inventory.adjustment', string='Adjustment', related='adjustment_line_id.adjustment_id', index=True)
    adjustment_line_id = fields.Many2one('stock.inventory.adjustment.count', string='Adjustment Line', index=True)