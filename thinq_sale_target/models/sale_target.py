# -*- coding: utf-8 -*-
from odoo import api, fields, models


class ThinqSalesTarget(models.Model):
    _name = "sale.target"
    _description = "Monthly Sales Target per Branch"
    _order = "period_year desc, period_month desc, company_id"
    _rec_name = "display_name"
    _inherit = ["mail.thread", "mail.activity.mixin"]

    company_id = fields.Many2one(
        "res.company",
        string="Branch",
        required=True,
        index=True,
        ondelete="restrict",
        tracking=True,
    )
    parent_company_id = fields.Many2one(
        "res.company",
        string="Company",
        related="company_id.parent_id",
        store=True,
        index=True,
    )
    period_year = fields.Char(
        string="Year",
        required=True,
        size=4,
        tracking=True,
    )
    period_month = fields.Selection(
        selection=[
            ('01', '01'), ('02', '02'), ('03', '03'),
            ('04', '04'), ('05', '05'), ('06', '06'),
            ('07', '07'), ('08', '08'), ('09', '09'),
            ('10', '10'), ('11', '11'), ('12', '12'),
        ],
        string="Month",
        required=True,
        tracking=True,
    )
    period_display = fields.Char(
        string="Period",
        compute="_compute_period_display",
        store=True,
    )
    currency_id = fields.Many2one(
        "res.currency",
        related="company_id.currency_id",
        string="Currency",
        readonly=True,
    )
    target_amount = fields.Monetary(
        string="Target",
        currency_field="currency_id",
        required=True,
        tracking=True,
    )
    display_name = fields.Char(
        compute="_compute_display_name",
        store=True,
    )

    _sql_constraints = [
        (
            "unique_company_period",
            "UNIQUE(company_id, period_year, period_month)",
            "A target already exists for this branch and period.",
        )
    ]

    @api.depends("period_year", "period_month")
    def _compute_period_display(self):
        for rec in self:
            if rec.period_year and rec.period_month:
                rec.period_display = "%s - %s" % (rec.period_year, rec.period_month)
            else:
                rec.period_display = False

    @api.depends("company_id", "period_display")
    def _compute_display_name(self):
        for rec in self:
            company_name = rec.company_id.name or ""
            period = rec.period_display or ""
            rec.display_name = "%s / %s" % (company_name, period) if period else company_name


