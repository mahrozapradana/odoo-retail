# -*- coding: utf-8 -*-
from odoo import models, fields, api, _
from odoo.exceptions import UserError


class RestartValidationWizard(models.TransientModel):
    _name = 'wiz.validation.restart'
    _description = 'Restart Validation Wizard'

    res_id = fields.Integer(string='Document ID', required=True)
    res_model = fields.Char(string='Document Model', required=True)
    review_ids = fields.Many2many(
        comodel_name='tier.review',
        string='Reviews to Restart',
        readonly=True,
        help='Reviews that will be deleted when restarting validation for current flow'
    )
    flow_display = fields.Char(
        string='Flows',
        compute='_compute_flow_display',
        help='Validation flows affected by this restart'
    )

    @api.depends('review_ids', 'review_ids.flow_id')
    def _compute_flow_display(self):
        for wizard in self:
            if wizard.review_ids:
                # Get all unique flow names from reviews
                flow_names = wizard.review_ids.mapped('flow_id.name')
                wizard.flow_display = ', '.join(sorted(set(flow_names))) if flow_names else _('No Flow')
            else:
                wizard.flow_display = _('No Flow')

    def action_confirm_restart(self):
        """Execute the restart validation by calling document's _restart_validation method."""
        self.ensure_one()

        if not self.review_ids:
            raise UserError(_('No reviews to restart.'))

        # Get the document record
        document = self.env[self.res_model].browse(self.res_id)
        if not document.exists():
            raise UserError(_('Document not found.'))

        # Call the actual restart validation logic
        document._restart_validation(self.review_ids)  # pyright: ignore[reportAttributeAccessIssue]

        # Return action to close wizard and refresh document view
        return {
            'type': 'ir.actions.act_window_close',
        }
