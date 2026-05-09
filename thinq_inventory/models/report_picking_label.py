from odoo import models, api
import ast

class ReportPickingProductLabel(models.AbstractModel):
    _name = 'report.thinq_inventory.report_picking_product_label_custom'
    _description = 'Picking Product Label Report'

    @api.model
    def _get_report_values(self, docids, data=None):
        """
        Override to provide custom data to the report template
        """
        products_data = []
        
        # Get products_data from wizard
        if data and data.get('wizard_id'):
            wizard = self.env['stock.picking.label.layout'].browse(data['wizard_id'])
            if wizard.exists() and wizard.products_data_json:
                try:
                    products_data = ast.literal_eval(wizard.products_data_json)
                except:
                    products_data = []
        
        return {
            'doc_ids': docids,
            'doc_model': 'product.product',
            'docs': self.env['product.product'].browse(docids),
            'products_data': products_data,
        }


class ReportProductLabelCustom(models.AbstractModel):
    _name = 'report.thinq_inventory.report_product_label_custom'
    _description = 'Product Label Custom Report'

    @api.model
    def _get_report_values(self, docids, data=None):
        """
        Override to provide custom data to the report template
        """
        # Get custom_quantity from context or data
        custom_quantity = 1
        
        if data and data.get('custom_quantity'):
            custom_quantity = int(data.get('custom_quantity', 1))
        elif self.env.context.get('custom_quantity'):
            custom_quantity = int(self.env.context.get('custom_quantity', 1))
        
        return {
            'doc_ids': docids,
            'doc_model': 'product.template',
            'docs': self.env['product.template'].browse(docids),
            'custom_quantity': custom_quantity,
        }