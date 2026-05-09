from odoo import models, fields, _, api, SUPERUSER_ID
from collections import defaultdict
from odoo.tools.float_utils import float_round

class ProductTemplate(models.Model):
    _inherit = 'product.template'

    l10n_id_product_code = fields.Char(
        string='L10N ID Product Code',
        help='Compatibility field for legacy/localization views that still reference l10n_id_product_code.',
    )

    def init(self):
        self._cr.execute("""
            ALTER TABLE product_template
            DROP CONSTRAINT IF EXISTS product_template_l10n_id_product_code_fkey
        """)
    
    is_frame = fields.Boolean(
        string='Is Frame',
        default=False,
        help='Penanda apabila produk merupakan frame'
    )

    is_plano = fields.Boolean(
        string='Is Plano',
        default=False,
        help='Penanda pengisian manual spesifikasi produk di POS'
    )
    
    is_lens = fields.Boolean(
        string='Is Lens',
        default=False,
        help='Penanda apabila produk merupakan lensa'
    )
    
    supplier_sku = fields.Char(
        string='Supplier SKU',
        help='Kode produk dari supplier (umum untuk semua produk)'
    )

    # Frame-specific fields
    material_id = fields.Many2one(
        'thinq.material',
        string='Material',
        help='Bahan Frame, e.g. Titanium, Metal, Plastic (khusus untuk Frame)'
    )
    
    color_id = fields.Many2one(
        'thinq.color',
        string='Color',
        help='Warna Frame, e.g. Black, Red, Green (khusus untuk Frame)'
    )

    frame_shape_id = fields.Many2one(
        'thinq.frame.shape',
        string='Frame Shape',
        help='Bentuk Frame, e.g. Round, Square (khusus untuk Frame)'
    )

    rim_size = fields.Float(
        string='Rim Size (mm)',
        help='Lebar Horizontal Frame dalam mm (khusus untuk Frame)',
        digits=(5, 1)
    )
    
    bridge_size = fields.Float(
        string='Bridge Size (mm)',
        help='Ukuran Jembatan Hidung dalam mm (khusus untuk Frame)',
        digits=(5, 1)
    )
    
    temple_size = fields.Float(
        string='Temple Size (mm)',
        help='Ukuran tangkai Frame dalam mm (khusus untuk Frame)',
        digits=(5, 1)
    )
    
    weight = fields.Float(
        string='Weight (gr)',
        help='Berat Frame dalam gr (khusus untuk Frame)',
        digits=(5, 1)
    )

    frame_height = fields.Float(
        string='Frame Height (mm)',
        help='Tinggi vertikal frame/lensa dalam mm (khusus untuk Frame)',
        digits=(5, 1)
    )
    
    # Lens-specific fields dengan format yang benar
    brand_id = fields.Many2one(
        'thinq.brand',
        string='Brand',
        help='Merek Lensa, e.g. Essilor Crizal, Optimoo L07 (khusus untuk Lensa)'
    )

    # Raw (hidden dari user)
    vitrum_spher = fields.Float(
        string='Vitrum Spherical (Raw)',
        help='Nilai spherical Lensa - Internal Storage',
        digits=(4, 2)
    )
    
    vitrum_cylndr = fields.Float(
        string='Vitrum Cylinder (Raw)',
        help='Nilai cylinder Lensa - Internal Storage',
        digits=(4, 2) 
    )

    add = fields.Float(
        string='Add (Raw)',
        help='Nilai Add lensa - Internal Storage',
        digits=(4, 2) 
    )

    is_branch_user = fields.Boolean(
        string='Is Branch User',
        compute='_compute_is_branch_user',
        help='True jika user login dari child company (branch)'
    )

    # Display - untuk user input/output dengan formatting + inverse functions
    vitrum_spher_display = fields.Char(
        string='Vitrum Spherical',
        compute='_compute_lens_display_values',
        inverse='_inverse_vitrum_spher_display',
        help='Spherical power with auto formatting: +1.75, -1.75, 0'
    )
    
    vitrum_cylndr_display = fields.Char(
        string='Vitrum Cylinder', 
        compute='_compute_lens_display_values',
        inverse='_inverse_vitrum_cylndr_display',
        help='Cylindrical power with auto formatting: +0.50, -0.75, 0'
    )
    
    add_display = fields.Char(
        string='Add',
        compute='_compute_lens_display_values',
        inverse='_inverse_add_display', 
        help='Add power with auto + prefix: +1.25'
    )

    product_parent_id = fields.Many2one(
        comodel_name='product.parent',
        string='Product Parent',
    )

    @api.depends_context('uid', 'company')
    def _compute_is_branch_user(self):
        """
        detect apakah user yang login adalah dari branch (child company).
        Branch adalah company yang memiliki parent_id.
        """
        for record in self:
            current_company = self.env.company
            record.is_branch_user = bool(current_company.parent_id)

    @api.onchange('is_plano')
    def _onchange_is_plano(self):
        """Ketika is_plano = True, set vitrum_spher, vitrum_cylndr, add = 0.00"""
        if self.is_plano:
            self.vitrum_spher = 0.00
            self.vitrum_cylndr = 0.00
            self.add = 0.00
            # Trigger recompute display fields
            self._compute_lens_display_values()

    # =================== ONCHANGE METHODS UNTUK REAL-TIME FORMATTING ===================

    @api.onchange('vitrum_spher_display')
    def _onchange_vitrum_spher_display(self):
        """Real-time formatting untuk Vitrum Sphere saat user mengetik"""
        if self.vitrum_spher_display is not False:
            try:
                value_str = str(self.vitrum_spher_display).strip()
                if value_str == '' or value_str == '0':
                    self.vitrum_spher = 0.00
                    self.vitrum_spher_display = "0"
                else:
                    # Parse input
                    value = float(value_str.replace(' ', ''))
                    self.vitrum_spher = round(value, 2)
                    
                    # Format ulang dengan tanda +/- yang benar
                    if self.vitrum_spher == 0:
                        self.vitrum_spher_display = "0"
                    elif self.vitrum_spher > 0:
                        self.vitrum_spher_display = f"+{self.vitrum_spher:.2f}"
                    else:
                        self.vitrum_spher_display = f"{self.vitrum_spher:.2f}"
                        
            except (ValueError, TypeError):
                # Jika input invalid, reset
                self.vitrum_spher = 0.00
                self.vitrum_spher_display = "0"

    @api.onchange('vitrum_cylndr_display') 
    def _onchange_vitrum_cylndr_display(self):
        """Real-time formatting untuk Vitrum Cylinder saat user mengetik"""
        if self.vitrum_cylndr_display is not False:
            try:
                value_str = str(self.vitrum_cylndr_display).strip()
                if value_str == '' or value_str == '0':
                    self.vitrum_cylndr = 0.00
                    self.vitrum_cylndr_display = "0"
                else:
                    # Parse input
                    value = float(value_str.replace(' ', ''))
                    self.vitrum_cylndr = round(value, 2)
                    
                    # Format ulang dengan tanda +/- yang benar
                    if self.vitrum_cylndr == 0:
                        self.vitrum_cylndr_display = "0"
                    elif self.vitrum_cylndr > 0:
                        self.vitrum_cylndr_display = f"+{self.vitrum_cylndr:.2f}"
                    else:
                        self.vitrum_cylndr_display = f"{self.vitrum_cylndr:.2f}"
                        
            except (ValueError, TypeError):
                # Jika input invalid, reset
                self.vitrum_cylndr = 0.00
                self.vitrum_cylndr_display = "0"

    @api.onchange('add_display')
    def _onchange_add_display(self):
        """Real-time formatting untuk Add saat user mengetik (selalu positif dengan +)"""
        if self.add_display is not False:
            try:
                value_str = str(self.add_display).strip().replace('+', '')
                if value_str == '' or value_str == '0':
                    self.add = 0.00
                    self.add_display = "+0.00"
                else:
                    # Parse input dan force positive
                    value = float(value_str.replace(' ', ''))
                    self.add = abs(round(value, 2))  # Force positive
                    
                    # Format ulang dengan + prefix
                    self.add_display = f"+{self.add:.2f}"
                        
            except (ValueError, TypeError):
                # Jika input invalid, reset
                self.add = 0.00
                self.add_display = "+0.00"

    # =================== COMPUTED & INVERSE METHODS (perlu buat save) ===================

    @api.constrains('add')
    def _check_add_positive(self):
        """Ensure Add field is always positive"""
        for record in self:
            if record.add < 0:
                record.add = abs(record.add)

    @api.depends('vitrum_spher', 'vitrum_cylndr', 'add')
    def _compute_lens_display_values(self):
        """Compute formatted display values for lens specifications"""
        for record in self:
            # Vitrum Sphere formatting: +1.75, -1.75, 0
            if record.vitrum_spher == 0:
                record.vitrum_spher_display = "0"
            elif record.vitrum_spher > 0:
                record.vitrum_spher_display = f"+{record.vitrum_spher:.2f}"
            else:
                record.vitrum_spher_display = f"{record.vitrum_spher:.2f}"
            
            # Vitrum Cylinder formatting: +0.50, -0.75, 0  
            if record.vitrum_cylndr == 0:
                record.vitrum_cylndr_display = "0"
            elif record.vitrum_cylndr > 0:
                record.vitrum_cylndr_display = f"+{record.vitrum_cylndr:.2f}"
            else:
                record.vitrum_cylndr_display = f"{record.vitrum_cylndr:.2f}"
                
            # Add formatting: always +1.25
            if record.add == 0:
                record.add_display = "+0.00"
            else:
                record.add_display = f"+{abs(record.add):.2f}"

    def _inverse_vitrum_spher_display(self):
        """Parse input dari vitrum_spher_display ke vitrum_spher"""
        for record in self:
            if record.vitrum_spher_display is not False:  # Handle False vs empty string
                try:
                    # Remove whitespace and common prefixes
                    value_str = str(record.vitrum_spher_display).strip()
                    if value_str == '' or value_str == '0':
                        record.vitrum_spher = 0.00
                    else:
                        # Convert ke float (tanda +/- akan otomatis dihandle)
                        value = float(value_str.replace(' ', ''))
                        record.vitrum_spher = round(value, 2)
                except (ValueError, TypeError):
                    # Jika input invalid, set ke 0
                    record.vitrum_spher = 0.00

    def _inverse_vitrum_cylndr_display(self):
        """Parse input dari vitrum_cylndr_display ke vitrum_cylndr"""
        for record in self:
            if record.vitrum_cylndr_display is not False:
                try:
                    value_str = str(record.vitrum_cylndr_display).strip()
                    if value_str == '' or value_str == '0':
                        record.vitrum_cylndr = 0.00
                    else:
                        value = float(value_str.replace(' ', ''))
                        record.vitrum_cylndr = round(value, 2)
                except (ValueError, TypeError):
                    record.vitrum_cylndr = 0.00

    def _inverse_add_display(self):
        """Parse input dari add_display ke add (selalu positif)"""
        for record in self:
            if record.add_display is not False:
                try:
                    value_str = str(record.add_display).strip().replace('+', '')
                    if value_str == '' or value_str == '0':
                        record.add = 0.00
                    else:
                        value = float(value_str.replace(' ', ''))
                        # Force positive
                        record.add = abs(round(value, 2))
                except (ValueError, TypeError):
                    record.add = 0.00

    # @api.depends('product_variant_ids')
    # def _compute_product_parent_id(self):
    #     for prod_tmpl in self:
    #         prod_tmpl.product_parent_id = prod_tmpl.product_variant_ids[:1].id
    
    # @api.model_create_multi
    # def create(self, vals_list):
    #     templates = super(ProductTemplate, self).create(vals_list)
    #     for vals in vals_list:
    #         if vals.get('name') and (vals.get('default_code') or vals.get('barcode')) and (
    #                 'product_parent_id' not in vals or not vals.get('product_parent_id')):
    #             # set default product_parent_id IF NULL
    #             product_parent = self.env['product.parent']
    #             product_code = vals['default_code'] if vals.get('default_code') else vals.get('barcode', '')
    #             get_product_parent = product_parent.sudo().search(
    #                 [('name', 'like', vals['name']),('code', 'like', product_code)], limit=1)
    #             if not get_product_parent:
    #                 get_product_parent = product_parent.create({
    #                     'code': product_code,
    #                     'name': vals['name']
    #                 })
    #             vals['product_parent_id'] = get_product_parent and get_product_parent.id
    #     return templates

    # def write(self, vals):
    #     res = super(ProductTemplate, self).write(vals)
    #     for template in self:
    #         if template.name and template.default_code and (not template.product_parent_id \
    #                 or 'product_parent_id' not in vals or not vals.get('product_parent_id')):
    #             product_name = vals.get('name', template.name)
    #             product_code = vals.get('default_code') or template.default_code or template.barcode
    #             # set default product_parent_id IF NULL
    #             product_parent = self.env['product.parent']
    #             get_product_parent = product_parent.sudo().search(
    #                 [('name', 'like', product_name),('code', 'like', product_code)], limit=1)
    #             if not get_product_parent:
    #                 get_product_parent = product_parent.create({
    #                     'code': product_code,
    #                     'name': product_name
    #                 })
    #             template.write({'product_parent_id': get_product_parent and get_product_parent.id})
    #     return res


class ProductProduct(models.Model):
    _inherit = 'product.product'

    reserved_quantity = fields.Float(
        'Reserved Stock',
        compute='_compute_reserved_quantity',
        digits='Product Unit of Measure',
        store=True
    )
    entity_id = fields.Many2one('res.company', string='Entity', compute='get_entity', store=True)
    branch_id = fields.Many2one('res.company', string='Branch', compute='get_entity', store=True)
    
    @api.depends('company_id')
    def get_entity(self):
        for rec in self:
            company_id = rec.env.user.company_id.id
            branch_id = False
            if rec.company_id and rec.company_id.parent_id:
                company_id = rec.company_id.sudo().parent_id.id
                branch_id = rec.company_id.id
            elif rec.company_id and not rec.company_id.parent_id:
                company_id = rec.company_id.id
            rec.entity_id = company_id
            rec.branch_id = branch_id
    
    @api.depends('stock_quant_ids.reserved_quantity')
    def _compute_reserved_quantity(self):
        for rec in self:
            qty = 0
            if rec.stock_quant_ids:
                qty = sum(rec.stock_quant_ids.mapped('reserved_quantity'))
            rec.reserved_quantity = qty
