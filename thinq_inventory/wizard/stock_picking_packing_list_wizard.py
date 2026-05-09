from odoo import _, api, fields, models
from odoo.exceptions import UserError


class StockPickingPackingListWizardLine(models.TransientModel):
    """
    Baris wizard Packing List.
    Setiap baris mewakili: Box Code + Product + Qty yang akan di-pack.
    Satu product BISA muncul di beberapa baris dengan box berbeda.
    """
    _name = 'stock.picking.packing.list.wizard.line'
    _description = 'Packing List Wizard Line'

    wizard_id = fields.Many2one(
        'stock.picking.packing.list.wizard',
        string='Wizard',
        ondelete='cascade',
    )
    box_code = fields.Char(string='Box Code', required=True)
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
    # Computed: cumulative packed qty per SKU di seluruh baris (sebagai info referensi)
    cumulative_qty = fields.Float(
        string='Cumulative in DO',
        compute='_compute_cumulative_qty',
        store=False,
    )
    demand_qty = fields.Float(
        string='Demand',
        compute='_compute_demand_qty',
        store=False,
    )

    @api.depends('wizard_id.line_ids', 'wizard_id.line_ids.qty_packed',
                 'wizard_id.line_ids.product_id', 'product_id')
    def _compute_cumulative_qty(self):
        for rec in self:
            if not rec.wizard_id or not rec.product_id:
                rec.cumulative_qty = 0.0
                continue
            rec.cumulative_qty = sum(
                l.qty_packed
                for l in rec.wizard_id.line_ids
                if l.product_id == rec.product_id
            )

    @api.depends('wizard_id.picking_id', 'product_id')
    def _compute_demand_qty(self):
        for rec in self:
            if not rec.wizard_id or not rec.wizard_id.picking_id or not rec.product_id:
                rec.demand_qty = 0.0
                continue
            move = rec.wizard_id.picking_id.move_ids_without_package.filtered(
                lambda m: m.product_id == rec.product_id
            )
            rec.demand_qty = sum(move.mapped('product_uom_qty'))


class StockPickingPackingListWizard(models.TransientModel):
    """
    Wizard Packing List — pengganti 'Assign Box'.

    Flow penggunaan:
    1. User isi 'Box Name' (header) → misal "Box 1"
    2. User scan/input SKU Code → produk otomatis ditambahkan ke tabel
       dengan box_code = Box Name aktif, qty +1 setiap scan.
       Jika baris dengan box_code + product yang sama sudah ada, qty di-increment.
    3. User bisa edit qty langsung di tabel jika ingin input bulk.
    4. Klik Save → disimpan ke stock.picking.packing.list (persistent).
    """
    _name = 'stock.picking.packing.list.wizard'
    _description = 'Packing List Wizard'

    picking_id = fields.Many2one(
        'stock.picking',
        string='Transfer',
        required=True,
        readonly=True,
    )
    # --- Header fields ---
    box_name = fields.Char(
        string='Box Name',
        help='Nama box aktif. Setiap produk yang ditambahkan via SKU Code '
             'akan otomatis terisi Box Code-nya sesuai nilai ini.',
    )
    sku_code = fields.Char(
        string='SKU Code',
        help='Input SKU atau scan barcode. Setiap scan menambah 1 qty ke baris '
             'yang sesuai (box + product). Jika belum ada, baris baru dibuat.',
    )
    # --- Lines ---
    line_ids = fields.One2many(
        'stock.picking.packing.list.wizard.line',
        'wizard_id',
        string='Packing List Lines',
    )
    available_product_ids = fields.Many2many(
        'product.product',
        string='Available Products',
        compute='_compute_available_products',
    )

    @api.depends('picking_id')
    def _compute_available_products(self):
        for rec in self:
            if rec.picking_id:
                rec.available_product_ids = rec.picking_id.move_ids_without_package.mapped('product_id')
            else:
                rec.available_product_ids = self.env['product.product']

    @api.onchange('sku_code')
    def _onchange_sku_code(self):
        """
        Dipanggil setiap user selesai input / scan SKU Code (tekan Enter/Tab).
        - Validasi Box Name harus sudah diisi.
        - Cari product berdasarkan default_code (SKU) dalam DO ini.
        - Jika sudah ada baris dengan box_code + product sama → increment qty +1.
        - Jika belum ada → tambah baris baru dengan qty 1.
        - Reset sku_code supaya siap untuk scan berikutnya.
        """
        if not self.sku_code:
            return

        sku = self.sku_code.strip()

        # Box Name wajib diisi sebelum scan
        if not self.box_name:
            self.sku_code = False
            return {
                'warning': {
                    'title': _('Box Name Kosong'),
                    'message': _('Silakan isi Box Name terlebih dahulu sebelum scan SKU.'),
                }
            }

        # Cari product di DO berdasarkan SKU (default_code)
        product = self.env['product.product'].search([
            ('default_code', '=', sku),
            ('id', 'in', self.available_product_ids.ids),
        ], limit=1)

        if not product:
            self.sku_code = False
            return {
                'warning': {
                    'title': _('SKU Tidak Ditemukan'),
                    'message': _(
                        "SKU '%s' tidak ditemukan dalam Delivery Order ini. "
                        "Pastikan SKU sesuai dengan produk yang ada di DO."
                    ) % sku,
                }
            }

        box_code = self.box_name.strip()

        # Cek apakah baris dengan box_code + product yang sama sudah ada
        existing_line = self.line_ids.filtered(
            lambda l: l.box_code == box_code and l.product_id == product
        )

        if existing_line:
            # Increment qty + 1
            existing_line[0].qty_packed += 1.0
        else:
            # Tambah baris baru dengan qty 1
            self.line_ids = [(0, 0, {
                'box_code': box_code,
                'product_id': product.id,
                'qty_packed': 1.0,
            })]

        # Reset SKU field supaya siap scan berikutnya
        self.sku_code = False

    def action_save(self):
        """
        Simpan packing list ke model persisten.
        Hapus dulu semua packing list lama untuk picking ini, lalu buat baru.
        Validasi qty dilakukan saat Validate Delivery (button_validate).
        """
        self.ensure_one()

        if not self.line_ids:
            raise UserError(_('Packing List kosong. Silakan tambahkan baris terlebih dahulu.'))

        for line in self.line_ids:
            if line.qty_packed <= 0:
                raise UserError(
                    _("Qty harus lebih dari 0 untuk produk '%s' di box '%s'.") % (
                        line.product_id.display_name, line.box_code
                    )
                )

        valid_products = self.picking_id.move_ids_without_package.mapped('product_id')
        for line in self.line_ids:
            if line.product_id not in valid_products:
                raise UserError(
                    _("Produk '%s' tidak ada dalam Delivery Order ini.") % line.product_id.display_name
                )

        # Hapus packing list lama, buat yang baru
        self.picking_id.packing_list_ids.unlink()

        packing_list_vals = []
        for line in self.line_ids:
            packing_list_vals.append({
                'picking_id': self.picking_id.id,
                'box_code': line.box_code,
                'product_id': line.product_id.id,
                'qty_packed': line.qty_packed,
            })

        self.env['stock.picking.packing.list'].create(packing_list_vals)

        return {'type': 'ir.actions.act_window_close'}