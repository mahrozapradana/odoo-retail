
# -*- coding: utf-8 -*-
# © 2026 Thinq Technology
from odoo import models, fields, api, _


class ProductEcommerceList(models.Model):
    _name = "product.ecommerce.line"
    _description = "Product E-Commerce List"
    _rec_name = 'ecommerce_id'

    product_tmpl_id = fields.Many2one('product.template', index=True, ondelete='cascade')
    ecommerce_id = fields.Many2one(
        comodel_name="master.ecommerce", required=True, string="E-Commerce", ondelete="cascade",
    )
    url = fields.Char(string="E-Commerce URL/Link", 
            help="E-commerce product URLs, example:"
                "https://tk.tokopedia.com/ZSmNjxv6q"
                "https://s.shopee.co.id/3LMrH11DyZ?share_channel_code=1")

    def action_redirect_to_url(self):
        self.ensure_one()
        if self.url:
            return {
                'type': 'ir.actions.act_url',
                'url': self.url,
                'target': 'new',
            }



class InheritProducts(models.Model):
    _inherit = 'product.template'

    ecommerce_lines = fields.One2many("product.ecommerce.line", "product_tmpl_id", tracking=1, string="E-Commerce List")

