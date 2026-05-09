from odoo import _, api, fields, models

class ReportInvoicePos(models.AbstractModel):
    _name = 'report.thinq_pos.report_pos_invoice'

    @api.model
    def _get_report_values(self, docids, data=None):
        orders = self.env['pos.order'].sudo().browse(docids)
        return {
            'docs': orders,
        }