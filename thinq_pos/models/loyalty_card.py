import base64
import io
from odoo import models, fields, api, _
import barcode
from barcode.writer import ImageWriter
from odoo.exceptions import ValidationError


class LoyaltyCard(models.Model):
    _inherit = 'loyalty.card'

    image_barcode = fields.Binary(
        string='Barcode Image',
        compute='_compute_image_barcode',
        store=True,
        readonly=True,
        help='Barcode image generated from the code in PNG format'
    )

    automate_loyalty_card_creation = fields.Boolean()

    @api.model
    def _load_pos_data_fields(self, config_id):
        fields = super()._load_pos_data_fields(config_id)
        if 'pack_ids' not in fields:
            fields.append('automate_loyalty_card_creation')
        return fields

    @api.depends('code')
    def _compute_image_barcode(self):
        """Generate barcode image from code field"""
        for record in self:
            if record.code:
                try:
                    # Generate barcode using Code128
                    code128 = barcode.get_barcode_class('code128')
                    barcode_instance = code128(record.code, writer=ImageWriter())
                    
                    # Save to BytesIO buffer
                    buffer = io.BytesIO()
                    barcode_instance.write(buffer, options={
                        'module_width': 0.4,
                        'module_height': 20.0,
                        'quiet_zone': 8.0,
                        'font_size': 12,
                        'text_distance': 6.0,
                        'write_text': True,
                        'dpi': 300,
                    })
                    
                    # Encode to base64
                    buffer.seek(0)
                    record.image_barcode = base64.b64encode(buffer.read())
                except Exception as e:
                    record.image_barcode = False
            else:
                record.image_barcode = False

    def generate_coupons_by_partner(self, program_id, partner_id):
        coupon_id = self.env['loyalty.card'].search([
            ('program_id', '=', program_id),
            ('partner_id', '=', partner_id)
        ], limit=1)
        if coupon_id:
            raise ValidationError(_('Already exist!'))
        coupon_id = self.env['loyalty.card'].create({
            'program_id': program_id,
            'points': 1,
            'expiration_date': False,
            'partner_id': partner_id
        })
        self.env['loyalty.history'].create({
            'description': "First Login Reward",
            'card_id': coupon_id.id,
            'issued': 1,
        })
        return coupon_id