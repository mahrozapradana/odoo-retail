# -*- coding: utf-8 -*-
# © 2026 Thinq Technology
from odoo import models, fields, api, _
from odoo.exceptions import ValidationError

class InheritCompany(models.Model):
    _inherit = 'res.company'

    company_latitude = fields.Float(string='Geo Latitude', digits=(10, 7), related='partner_id.partner_latitude', readonly=False)
    company_longitude = fields.Float(string='Geo Longitude', digits=(10, 7), related='partner_id.partner_longitude', readonly=False)
    company_address_complete = fields.Char(related='partner_id.contact_address_complete', readonly=True)
