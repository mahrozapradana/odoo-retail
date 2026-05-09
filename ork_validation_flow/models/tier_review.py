from odoo import api, fields, models


class TierReview(models.Model):
    _inherit = 'tier.review'

    reviewer_ids = fields.Many2many(context={'active_test': False})
    multiple_reviewer_ids = fields.Many2many(related='definition_id.reviewer_ids', readonly=True)
    flow_id = fields.Many2one(related="definition_id.flow_id", readonly=True)

    def _log_history(self, status, done_by_id, reviewed_date):
        """Record the review history when the review status changes."""
        self.ensure_one()
        display_status = dict(self.fields_get(["status"])["status"]["selection"])[status]

        # Get flow names for historical record
        flow_names = self.definition_id.flow_id.name or ''

        history_vals = {
            'name': self.name,
            'status': status,
            'display_status': display_status,
            'model': self.model,
            'res_id': self.res_id,
            'definition_id': self.definition_id.id,
            'company_id': self.company_id.id,
            'done_by': done_by_id,
            'requested_by': self.requested_by.id if self.requested_by else False,
            'requested_date': self.create_date,
            'reviewed_date': reviewed_date,
            'comment': self.comment,
            'sequence': self.sequence,
            'flow_names': flow_names,
        }
        self.env['tier.validation.history'].sudo().create([history_vals])

    @api.model
    def _get_reviewer_fields(self):
        res = super()._get_reviewer_fields()
        return res + ['multiple_reviewer_ids']

    def _get_reviewers(self):
        return super()._get_reviewers() | self.multiple_reviewer_ids

    def write(self, vals):
        """Override write method to record history on status change."""
        # Check for status change before any modification
        if 'status' in vals:
            for record in self:
                old_status = record.status
                new_status = vals['status']

                # Only record history for meaningful transitions
                if (old_status != new_status and
                        new_status in ['approved', 'rejected']):
                    # Record history BEFORE the actual write
                    record._log_history(new_status, vals.get('done_by'),
                                        vals.get('reviewed_date'))

        return super(TierReview, self).write(vals)
