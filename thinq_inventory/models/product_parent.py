# -*- coding: utf-8 -*-
from odoo import models, fields, api


class ProductParent(models.Model):
    _name = 'product.parent'
    _description = 'Product Parent'
    _order = 'name'

    name = fields.Char(string='Name', required=True)
    code = fields.Char(string='Code')
    image = fields.Binary(string='Image', attachment=True)
    product_count = fields.Integer(
        string='Products',
        compute='_compute_product_count',
    )

    _sql_constraints = [
        ('code_unique', 'UNIQUE(code)', 'Product Parent Code must be unique!'),
    ]

    @api.depends('product_count')
    def _compute_product_count(self):
        for rec in self:
            rec.product_count = self.env['product.product'].search_count([
                ('product_parent_id', '=', rec.id)
            ])

    def action_view_products(self):
        self.ensure_one()
        return {
            'name': 'Products',
            'type': 'ir.actions.act_window',
            'res_model': 'product.product',
            'view_mode': 'list,form',
            'domain': [('product_parent_id', '=', self.id)],
            'context': {'default_product_parent_id': self.id},
        }