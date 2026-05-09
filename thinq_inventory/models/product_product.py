# -*- coding: utf-8 -*-
from odoo import models, fields


class ProductProduct(models.Model):
    _inherit = 'product.product'

    product_parent_id = fields.Many2one(
        comodel_name='product.parent',
        string='Product Parent',
    )

    @api.model_create_multi
    def create(self, vals_list):
        products = super(ProductProduct, self.with_context(create_product_product=False)).create(vals_list)
        for vals in vals_list:
            if vals.get('name') and (vals.get('default_code') or vals.get('barcode')) and (
                    'product_parent_id' not in vals or not vals.get('product_parent_id')):
                # set default product_parent_id IF NULL
                product_parent = self.env['product.parent']
                product_code = vals['default_code'] if vals.get('default_code') else vals.get('barcode', '')
                get_product_parent = product_parent.sudo().search(
                    [('name', 'like', vals['name']),('code', 'like', product_code)], limit=1)
                if not get_product_parent:
                    get_product_parent = product_parent.create({
                        'code': product_code,
                        'name': vals['name']
                    })
                vals['product_parent_id'] = get_product_parent and get_product_parent.id
        return products

    def write(self, values):
        res = super(ProductProduct, self).write(values)
        for product in self:
            if product.name and product.default_code and (not product.product_parent_id \
                    or 'product_parent_id' not in vals or not vals.get('product_parent_id')):
                product_name = vals.get('name', product.name)
                product_code = vals.get('default_code') or product.default_code or product.barcode
                # set default product_parent_id IF NULL
                product_parent = self.env['product.parent']
                get_product_parent = product_parent.sudo().search(
                    [('name', 'like', product_name),('code', 'like', product_code)], limit=1)
                if not get_product_parent:
                    get_product_parent = product_parent.create({
                        'code': product_code,
                        'name': product_name
                    })
                product.write({'product_parent_id': get_product_parent and get_product_parent.id})
        return res