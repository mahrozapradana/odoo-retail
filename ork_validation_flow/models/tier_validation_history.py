import pytz
from odoo import api, fields, models


class TierValidationHistory(models.Model):
    _name = 'tier.validation.history'
    _description = 'Tier Validation History'
    _order = 'reviewed_date desc'

    name = fields.Char()
    status = fields.Char()
    display_status = fields.Char()
    model = fields.Char(string="Related Document Model", index=True)
    res_id = fields.Many2oneReference(string="Related Document ID", index=True, model_field="model")
    definition_id = fields.Many2one(comodel_name="tier.definition", ondelete="set null")
    company_id = fields.Many2one(comodel_name="res.company")
    done_by = fields.Many2one(comodel_name="res.users")
    requested_by = fields.Many2one(comodel_name="res.users")
    requested_date = fields.Datetime(string="Requested Date")
    requested_formated_date = fields.Char(
        string="Requested Formated Date", compute="_compute_requested_formated_date"
    )
    reviewed_date = fields.Datetime(string="Validation Date")
    reviewed_formated_date = fields.Char(
        string="Validation Formated Date", compute="_compute_reviewed_formated_date"
    )
    comment = fields.Char(string="Comments")
    sequence = fields.Integer(string="Tier")
    review_id = fields.Many2one(comodel_name="tier.review", string="Review",
                                required=False, ondelete="set null")
    # flow_ids = fields.Many2many(  # NOTE: old implementation
    #     comodel_name="tier.definition.flow",
    #     related="definition_id.flow_ids",
    #     string="Flows",
    #     readonly=True,
    #     help="Validation flows associated with this review"
    # )
    flow_id = fields.Many2one(related="definition_id.flow_id")
    flow_names = fields.Char(
        string="Flow Names",
        help="Comma-separated flow names stored for historical purposes"
    )

    @api.depends_context("tz")
    def _compute_requested_formated_date(self):
        timezone = self._context.get("tz") or self.env.user.partner_id.tz or "UTC"
        for history in self:
            if not history.requested_date:
                history.requested_formated_date = False
                continue
            requested_date_utc = pytz.timezone("UTC").localize(history.requested_date)
            requested_date_tz = requested_date_utc.astimezone(pytz.timezone(timezone))
            history.requested_formated_date = requested_date_tz.replace(tzinfo=None, microsecond=0)

    @api.depends_context("tz")
    def _compute_reviewed_formated_date(self):
        timezone = self._context.get("tz") or self.env.user.partner_id.tz or "UTC"
        for history in self:
            if not history.reviewed_date:
                history.reviewed_formated_date = False
                continue
            reviewed_date_utc = pytz.timezone("UTC").localize(history.reviewed_date)
            reviewed_date_tz = reviewed_date_utc.astimezone(pytz.timezone(timezone))
            history.reviewed_formated_date = reviewed_date_tz.replace(tzinfo=None)
