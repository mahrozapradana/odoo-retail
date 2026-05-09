from odoo import _, api, fields, models
from odoo.exceptions import UserError

class BarcodeScannerWizard(models.TransientModel):
    _name = 'barcode.scanner.wizard'
    _description = 'Barcode Scanner Wizard'

    adjustment_id = fields.Many2one(
        'stock.inventory.adjustment', 
        string='Adjustment', 
        required=True,
        default=lambda self: self._get_default_adjustment_id()
    )
    barcode = fields.Char(string='Barcode')
    product_id = fields.Many2one('product.product', string='Product', readonly=True)
    location_id = fields.Many2one('stock.location', string='Location')
    counted_qty = fields.Float(string='Quantity to Add', default=1.0)
    message = fields.Html(string='Message', readonly=True)
    
    # New field: One2many untuk daftar produk yang sudah di-scan
    scanned_line_ids = fields.One2many(
        'barcode.scanner.wizard.line',
        'wizard_id',
        string='Scanned Products',
        readonly=True
    )

    def _get_default_adjustment_id(self):
        """Get adjustment_id from context"""
        return (self.env.context.get('default_adjustment_id') or 
                self.env.context.get('adjustment_id'))

    @api.onchange('barcode')
    def _onchange_barcode(self):
        if self.barcode:
            # Cari di field 'barcode' DAN 'default_code'
            product = self.env['product.product'].search([
                '|',
                ('barcode', '=', self.barcode),
                ('default_code', '=', self.barcode)
            ], limit=1)
            
            if product:
                self.product_id = product
                
                # Auto-select location jika hanya ada 1 location
                if not self.location_id and len(self.adjustment_id.location_ids) == 1:
                    self.location_id = self.adjustment_id.location_ids[0]
                
                # Auto-add jika location sudah ada
                if self.location_id:
                    self._auto_add_count()
                else:
                    self.message = f'<span class="text-success"><i class="fa fa-check-circle"></i> Product found: <strong>{product.name}</strong></span><br/><span class="text-warning">Please select a location to continue.</span>'
            else:
                self.product_id = False
                self.location_id = False
                self.message = f'<span class="text-danger"><i class="fa fa-exclamation-circle"></i> Product with barcode <strong>\'{self.barcode}\'</strong> not found!</span>'

    def _auto_add_count(self):
        """Auto add count when barcode scanned (like auto-enter)"""
        if not self.product_id or not self.location_id:
            return
            
        # Cari existing count line di database
        count_line = self.env['stock.inventory.adjustment.count'].search([
            ('adjustment_id', '=', self.adjustment_id.id),
            ('product_id', '=', self.product_id.id),
            ('location_id', '=', self.location_id.id)
        ], limit=1)
        
        # Get on_hand quantity
        quants = self.env['stock.quant'].search([
            ('product_id', '=', self.product_id.id),
            ('location_id', '=', self.location_id.id)
        ])
        on_hand = sum(quants.mapped('quantity'))
        
        if count_line:
            # Update existing line
            old_qty = count_line.counted_qty
            count_line.counted_qty += self.counted_qty
            new_different_qty = count_line.counted_qty - on_hand
            self.message = f'<span class="text-success"><i class="fa fa-check-circle"></i> <strong>Updated:</strong> {self.product_id.name}<br/>Previous qty: <strong>{old_qty}</strong> → New qty: <strong>{count_line.counted_qty}</strong></span>'
            
            # Update wizard line
            wizard_line = self.scanned_line_ids.filtered(
                lambda l: l.product_id == self.product_id and l.location_id == self.location_id
            )
            if wizard_line:
                wizard_line.counted_qty = count_line.counted_qty
                wizard_line.different_qty = new_different_qty
            else:
                # Create wizard line jika belum ada
                self._create_wizard_line(count_line.counted_qty, on_hand, new_different_qty)
        else:
            # Create new line
            different_qty = self.counted_qty - on_hand
            count_line = self.env['stock.inventory.adjustment.count'].create({
                'adjustment_id': self.adjustment_id.id,
                'product_id': self.product_id.id,
                'location_id': self.location_id.id,
                'on_hand': on_hand,
                'counted_qty': self.counted_qty,
                'generated': False,
            })
            self.message = f'<span class="text-success"><i class="fa fa-check-circle"></i> <strong>Added:</strong> {self.product_id.name}<br/>Quantity: <strong>{self.counted_qty}</strong><br/>On Hand: <strong>{on_hand}</strong></span>'
            
            # Create wizard line
            self._create_wizard_line(self.counted_qty, on_hand, different_qty)
        
        # Clear barcode for next scan
        self.barcode = ''
        self.product_id = False

    def _create_wizard_line(self, counted_qty, on_hand, different_qty):
        """Create wizard line untuk display di tabel (in-memory)"""
        new_line = self.env['barcode.scanner.wizard.line'].new({
            'product_id': self.product_id.id,
            'location_id': self.location_id.id,
            'on_hand': on_hand,
            'counted_qty': counted_qty,
            'different_qty': different_qty,
        })
        # Tambahkan line baru ke scanned_line_ids
        self.scanned_line_ids |= new_line

    @api.onchange('location_id')
    def _onchange_location_id(self):
        """Trigger auto-add when location is selected and product exists"""
        if self.location_id and self.product_id:
            self._auto_add_count()

    def action_add_count(self):
        """Manual add to count button"""
        self.ensure_one()
        
        if not self.product_id:
            raise UserError(_("Product not found! Please check the barcode."))
        
        if not self.location_id:
            raise UserError(_("Please select a location!"))
        
        self._auto_add_count()
        
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _('Success'),
                'message': self.message,
                'type': 'success',
                'sticky': False,
            }
        }
    
    def action_scan_another(self):
        """Continue scanning - reset fields"""
        self.barcode = ''
        self.product_id = False
        self.message = ''
        
        return {
            'type': 'ir.actions.act_window',
            'name': _('Scan Barcode'),
            'res_model': 'barcode.scanner.wizard',
            'view_mode': 'form',
            'res_id': self.id,
            'target': 'new',
            'context': {
                'default_adjustment_id': self.adjustment_id.id,
                'default_location_id': self.location_id.id if self.location_id else False,
            }
        }

class BarcodeScannerWizardLine(models.TransientModel):
    _name = 'barcode.scanner.wizard.line'
    _description = 'Barcode Scanner Wizard Line'
    _order = 'id desc'

    wizard_id = fields.Many2one('barcode.scanner.wizard', string='Wizard', required=True, ondelete='cascade')
    product_id = fields.Many2one('product.product', string='Product', required=True, readonly=True)
    location_id = fields.Many2one('stock.location', string='Location', required=True, readonly=True)
    on_hand = fields.Float(string='On Hand', readonly=True)
    counted_qty = fields.Float(string='Counted', readonly=True)
    different_qty = fields.Float(string='Different', readonly=True)