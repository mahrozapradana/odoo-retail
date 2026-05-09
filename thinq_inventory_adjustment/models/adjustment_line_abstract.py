from odoo import _, api, fields, models

class AdjustmentLineAbstract(models.AbstractModel):
    _name = 'adjustment.line'
    _description = 'Adjustment Line Abstract'

    adjustment_id = fields.Many2one('stock.inventory.adjustment', string='Inventory Adjustment', ondelete='cascade', index=True)
    product_id = fields.Many2one('product.product', string='Product', required=True, index=True)
    location_id = fields.Many2one('stock.location', string='Location', required=True, index=True)
    on_hand = fields.Float('On Hand', digits='Product Unit of Measure', compute='_compute_on_hand', inverse='_inverse_on_hand', store=True, index=True)
    counted_qty = fields.Float('Counted', digits='Product Unit of Measure', required=True, index=True)
    different_qty = fields.Float('Different', digits='Product Unit of Measure', compute='_compute_different', store=True, index=True)

    def _inverse_on_hand(self):
        return True

    @api.depends('product_id', 'location_id')
    def _compute_on_hand(self):
        for rec in self:
            rec.on_hand = rec.product_id.with_context(location=rec.location_id.id).qty_available

    @api.depends('counted_qty', 'on_hand')
    def _compute_different(self):
        for rec in self:
            rec.different_qty = rec.counted_qty - rec.on_hand
