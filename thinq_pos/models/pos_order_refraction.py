# -*- coding: utf-8 -*-
from odoo import api, models, fields


class PosOrderRefraction(models.Model):
    _name = 'pos.order.refraction'
    _description = 'Lens Prescription Data for POS Order'
    _rec_name = 'name'
    _order = 'name ASC'

    product_key = fields.Char('Product Key')
    product_id = fields.Many2one('product.product', string='Product', domain=[('is_lens', '=', True)])
    p_vitrum_spher = fields.Float('Product Vitrum Spher', compute="_compute_props", digits=(4, 2))
    p_vitrum_cylndr = fields.Float('Product Vitrum Cylndr', compute="_compute_props", digits=(4, 2))
    p_add = fields.Float('Product Add', compute="_compute_props", digits=(4, 2))
    name = fields.Char(string='Lens Name', required=True, help="Name of the lens")
    pos_order_id = fields.Many2one('pos.order', string='POS Order', ondelete='cascade', help="Reference to the POS order")
    frame_name = fields.Char(string='Frame', help="Name or model of the frame used")
    frame_shape_id = fields.Many2one('thinq.frame.shape','Shape',index=True)
    frame_id = fields.Many2one('product.product', domain=[('is_frame', '=', True)], string='Frame', help="Name or model of the frame used")
    side = fields.Selection([('L', 'Left'), ('R', 'Right')], string='Side', help="Lens side: Left or Right")
    
    # Raw - untuk internal storage (hidden dari user)
    vitrum_spher = fields.Float(string='Vitrum Sphere (Raw)', digits=(4, 2), help="Spherical power - internal storage")
    vitrum_cylndr = fields.Float(string='Vitrum Cylinder (Raw)', digits=(4, 2), help="Cylindrical power - internal storage")
    add = fields.Float(string='Add (Raw)', digits=(4, 2), help="Add power - internal storage")
    
    # Other fields remain the same
    axis = fields.Integer(string='Axis', required=True, help="Axis angle")
    prima_basis = fields.Char(string='Prisma Basis', help="Prism base value")
    pd = fields.Float(string='MPD', required=True, help="Near Pupillary Distance")
    erc = fields.Char(string='Eye Rotation Center (ERC)', help="ERC measurement")
    ocular_dominance = fields.Char(string='Ocular Dominance (OD)', help="Dominant eye")

    # Display - untuk user input/output dengan formatting
    vitrum_spher_display = fields.Char(
        string='Vitrum Sphere',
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

    # =================== COMPUTED & INVERSE METHODS ===================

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
            if record.vitrum_spher_display is not False:
                try:
                    value_str = str(record.vitrum_spher_display).strip()
                    if value_str == '' or value_str == '0':
                        record.vitrum_spher = 0.00
                    else:
                        value = float(value_str.replace(' ', ''))
                        record.vitrum_spher = round(value, 2)
                except (ValueError, TypeError):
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
                        record.add = abs(round(value, 2))
                except (ValueError, TypeError):
                    record.add = 0.00

    @api.onchange('product_id')
    def onchange_product(self):
        if self.product_id and self.product_id.is_plano:
            self.vitrum_spher = 0.0
            self.vitrum_cylndr = 0.0
            self.axis = 0
            self.prima_basis = ''
            self.add = 0.0
            self.pd = 0.0
        elif self.product_id:
            self.vitrum_spher = getattr(self.product_id, 'vitrum_spher', 0.0)
            self.vitrum_cylndr = getattr(self.product_id, 'vitrum_cylndr', 0.0) 
            self.add = abs(getattr(self.product_id, 'add', 0.0))
        if self.product_id:
            self.name = self.product_id.name
        # Trigger recompute display fields
        self._compute_lens_display_values()

    @api.onchange('frame_id')
    def onchange_frame_id(self):
        self.frame_name = self.frame_id.name if self.frame_id else ''

    @api.depends('product_id')
    def _compute_props(self):
        for record in self:
            if record.product_id and record.product_id.is_plano:
                record.p_vitrum_spher = 0.0
                record.p_vitrum_cylndr = 0.0
                record.p_add = 0.0
            elif record.product_id:
                record.p_vitrum_spher = getattr(record.product_id, 'vitrum_spher', 0.0)
                record.p_vitrum_cylndr = getattr(record.product_id, 'vitrum_cylndr', 0.0)
                record.p_add = abs(getattr(record.product_id, 'add', 0.0))
            else:
                record.p_vitrum_spher = 0.0
                record.p_vitrum_cylndr = 0.0
                record.p_add = 0.0

    @api.model
    def create_refractions(self, order_ref, product_ids):
        order_id = self.env['pos.order'].sudo().search([
                ('pos_reference', '=', order_ref)
            ], limit=1, order='id desc')

        ids = []
        order_id.refraction_line_ids = [(6,0,[])]
        for _product in product_ids:
            self._create_refraction(ids, _product, order_id, f"{_product.get('product_id', 0)}-{_product.get('line_index', 0)}")
        return ids

    def _create_refraction(self, ids, _product, order_id, product_key):
        refraction_id = self.search([('product_key','=',product_key),('pos_order_id','=',order_id.id)],limit=1)
        if not refraction_id:
            product_id = self.env['product.product'].browse(_product.get('product_id', 0))
            data = {
                'product_key': product_key,
                'product_id': product_id.id,
                'name': product_id.name,
                'pos_order_id': order_id.id,
                'vitrum_spher': 0.0 if product_id.is_plano else product_id.vitrum_spher,
                'vitrum_cylndr': 0.0 if product_id.is_plano else product_id.vitrum_cylndr,
                'axis': 0,
                'prima_basis': '',
                'add': 0.0 if product_id.is_plano else abs(product_id.add),
                'pd': 0.0,
            }
            refraction_id = self.create(data)
        
        refract_data = {
            'product_key':refraction_id.product_key,
            'product_id':refraction_id.product_id.id,
            'name':refraction_id.product_id.name,
            'pos_order_id':order_id.id,
            'vitrum_spher':refraction_id.vitrum_spher,
            'vitrum_cylndr':refraction_id.vitrum_cylndr,
            'axis':refraction_id.axis,
            'prima_basis':refraction_id.prima_basis,
            'add':refraction_id.add,
            'pd':refraction_id.pd,
        }
        
        ids.append({
            'id': refraction_id.id,
            'data': refract_data
        })

    @api.model
    def show_refractions(self, order_ref):
        order_id = self.env['pos.order'].sudo().search([
                ('pos_reference', '=', order_ref)
            ], limit=1, order='id desc')

        ids = []

        refraction_ids = self.sudo().search([
                ('pos_order_id', '=', order_id.id)
            ])

        if refraction_ids:
            for obj in refraction_ids:
                data = {
                    'product_id': obj.product_id.id,
                    'name': obj.product_id.name,
                    'frame_id': obj.frame_id.id if obj.frame_id else False,
                    'frame_name': obj.frame_name,
                    'pos_order_id': obj.pos_order_id.id,
                    'vitrum_spher': obj.vitrum_spher,
                    'vitrum_cylndr': obj.vitrum_cylndr,
                    'prima_basis': obj.prima_basis,
                    'axis': obj.axis,
                    'add': obj.add,
                    'pd': obj.pd
                }

                ids.append({
                        'id': obj.id,
                        'data': data
                    })
        return ids

    @api.model
    def available_refractions(self, order_ref):
        ids = []

        order_id = self.env['pos.order'].sudo().search([
                ('pos_reference', '=', order_ref)
            ], limit=1, order='id desc')

        if order_id:
            refraction_ids = self.sudo().search([
                ('pos_order_id', '=', order_id.id)
            ])

            if refraction_ids:
                ids = [obj.id for obj in refraction_ids]

        return ids

    @api.model
    def clean_refractions_data(self, order_ref):
        ids = []

        order_id = self.env['pos.order'].sudo().search([
                ('pos_reference', '=', order_ref)
            ], limit=1, order='id desc')

        if order_id:
            refraction_ids = self.sudo().search([
                ('pos_order_id', '=', order_id.id)
            ])

            if refraction_ids:
                for obj in refraction_ids:
                    obj.unlink()
                return True

        return False

    @api.model
    def action_delete_record(self, ids):
        for id in ids:
            record = self.sudo().browse(id)
            record.unlink()