from odoo import models, fields

class ReportPosOrderInherit(models.Model):
    _inherit = 'report.pos.order'
    
    margin = fields.Float(
        string='Margin',
        readonly=True,
        groups='base.group_no_one'  # Hanya admin yang bisa lihat
    )