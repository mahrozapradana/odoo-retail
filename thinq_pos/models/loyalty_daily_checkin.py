from odoo import models, fields, api
from odoo.exceptions import ValidationError


class LoyaltyDailyCheckin(models.Model):
    _name = 'loyalty.daily.checkin'
    _description = 'Daily Check-in Configuration'
    _order = 'code'

    name = fields.Char(string='Name', required=True)
    code = fields.Char(string='Code', required=True, help='Unique code')
    point = fields.Float(string='Point', required=True, help='Jumlah poin untuk masing-masing daily checkin')

    _sql_constraints = [
        ('code_unique', 'UNIQUE(code)', 'Code must be unique! This code is already used.')
    ]
