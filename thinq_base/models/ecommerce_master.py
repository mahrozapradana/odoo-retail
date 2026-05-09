
# -*- coding: utf-8 -*-
# © 2026 Thinq Technology
from odoo import models, fields, api, _

class MasterEcommerce(models.Model):
    _name = "master.ecommerce"
    _description = "Master E-Commerce"

    name = fields.Char(string="E-Commerce Name", required=True, index=True)
    active = fields.Boolean(default=True, help="Set active to false to hide the E-Commerce without removing it.")
