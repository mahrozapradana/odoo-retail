# -*- coding: utf-8 -*-
from odoo import fields, models


class SaleTargetReport(models.Model):
    _name = "sale.target.report"
    _description = "Target vs Achievement Report per Branch"
    _auto = False
    _order = "period_year desc, period_month desc, company_id"

    company_id = fields.Many2one("res.company", string="Branch", readonly=True)
    parent_company_id = fields.Many2one("res.company", string="Company", readonly=True)
    period_year = fields.Char(string="Year", readonly=True)
    period_month = fields.Char(string="Month", readonly=True)
    currency_id = fields.Many2one("res.currency", string="Currency", readonly=True)
    target_amount = fields.Monetary(string="Target", readonly=True, currency_field="currency_id")
    achievement_amount = fields.Monetary(string="Achievement (incl. tax)", readonly=True, currency_field="currency_id")
    achievement_amount_untaxed = fields.Monetary(string="Achievement (excl. tax)", readonly=True, currency_field="currency_id")
    achievement_percentage = fields.Float(string="Achievement %", readonly=True, digits=(16, 2))
    period_display = fields.Char(string="Period", readonly=True)

    @property
    def _table_query(self):
        sale_report_sql = self.env['sale.report']._query()
        return f"""
            SELECT
                st.id AS id,
                st.company_id AS company_id,
                rc.parent_id AS parent_company_id,
                st.period_year AS period_year,
                st.period_month AS period_month,
                rc.currency_id AS currency_id,
                st.target_amount AS target_amount,
                COALESCE(SUM(sr.price_total), 0) AS achievement_amount,
                COALESCE(SUM(sr.price_subtotal), 0) AS achievement_amount_untaxed,
                CASE
                    WHEN st.target_amount = 0 THEN 0
                    ELSE COALESCE(SUM(sr.price_total), 0) / st.target_amount * 100
                END AS achievement_percentage,
                st.period_year || ' - ' || st.period_month AS period_display
            FROM sale_target st
            JOIN res_company rc ON rc.id = st.company_id
            LEFT JOIN ({sale_report_sql}) sr
                ON  sr.company_id = st.company_id
                AND EXTRACT(YEAR  FROM sr.date)::text = st.period_year
                AND to_char(EXTRACT(MONTH FROM sr.date)::int, 'FM00') = st.period_month
                AND sr.state IN ('sale', 'done', 'paid', 'invoiced')
            GROUP BY
                st.id,
                st.company_id,
                rc.parent_id,
                st.period_year,
                st.period_month,
                rc.currency_id,
                st.target_amount
        """
