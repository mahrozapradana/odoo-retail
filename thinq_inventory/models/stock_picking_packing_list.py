from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


class StockPickingPackingList(models.Model):
    """
    Packing List Line: breakdown product per box per picking.
    Satu baris = satu box + satu product + qty yang di-pack.

    Relasi ke stock.move (DO line) ditambahkan agar validasi dan report
    bisa membedakan product mana yang didefinisikan di packing list
    dan mana yang tidak.

    Contoh:
        Box 1 | Product A (move_id=x) | 20
        Box 2 | Product A (move_id=x) | 10
        -     | Product B (tidak ada di packing list)
    """
    _name = 'stock.picking.packing.list'
    _description = 'Packing List Line'
    _order = 'picking_id, box_code, product_id'

    picking_id = fields.Many2one(
        'stock.picking',
        string='Picking',
        required=True,
        ondelete='cascade',
        index=True,
    )
    # Relasi ke DO line (stock.move) — satu packing list line terikat ke satu move
    move_id = fields.Many2one(
        'stock.move',
        string='DO Line',
        domain="[('picking_id', '=', picking_id)]",
        ondelete='cascade',
        index=True,
    )
    box_code = fields.Char(
        string='Box Code',
        required=True,
    )
    product_id = fields.Many2one(
        'product.product',
        string='Product',
        required=True,
    )
    product_uom_id = fields.Many2one(
        'uom.uom',
        string='Unit',
        related='product_id.uom_id',
        readonly=True,
    )
    qty_packed = fields.Float(
        string='Qty',
        required=True,
        digits='Product Unit of Measure',
        default=1.0,
    )

    @api.constrains('qty_packed')
    def _check_qty_packed(self):
        for rec in self:
            if rec.qty_packed <= 0:
                raise ValidationError(_(
                    "Qty must be greater than 0 for product '%s' in box '%s'."
                ) % (rec.product_id.display_name, rec.box_code))

    @api.onchange('product_id')
    def _onchange_product_id(self):
        """Auto-set move_id ketika product dipilih di wizard/inline."""
        if self.product_id and self.picking_id:
            move = self.picking_id.move_ids_without_package.filtered(
                lambda m: m.product_id == self.product_id
            )
            self.move_id = move[0] if move else False