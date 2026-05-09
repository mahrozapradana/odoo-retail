# -*- coding: utf-8 -*-
from datetime import date, timedelta
from dateutil.relativedelta import relativedelta

from odoo import api, models


class SaleTargetDashboard(models.Model):
    _inherit = "sale.target"

    # ------------------------------------------------------------------
    # Public RPC endpoint
    # ------------------------------------------------------------------

    @api.model
    def get_sale_target_dashboard_data(self, date=False, company_id=False, card_period="today", branch_period="monthly"):
        """Return all data needed by the Sales Target Dashboard OWL component.

        Parameters
        ----------
        date : str or False
            ISO date string (YYYY-MM-DD).  Defaults to today.
        company_id : int or False
            ``res.company`` id for the selected branch.
            Defaults to the current user's company.
        card_period : str
            One of ``'today'``, ``'this_week'``, ``'this_month'``.
        """
        # --- resolve date & company ------------------------------------
        today = date if isinstance(date, type(None.__class__)) else None
        if date and isinstance(date, str):
            from datetime import datetime as _dt
            ref_date = _dt.strptime(date, "%Y-%m-%d").date()
        else:
            from datetime import date as _date
            ref_date = _date.today()

        company = self.env["res.company"].browse(company_id) if company_id else self.env.company
        if not company.exists():
            company = self.env.company

        # --- date ranges -----------------------------------------------
        cur_start, cur_end, prev_start, prev_end = self._std_date_range(ref_date, card_period)

        # --- fetch stats for current & previous periods ----------------
        cur_so = self._fetch_so_net(company.id, cur_start, cur_end)
        cur_pos = self._fetch_pos_net(company.id, cur_start, cur_end)
        cur = self._merge_stats(cur_so, cur_pos)
        cur_partner_ids = cur_so["partner_ids"] | cur_pos["partner_ids"]
        cur["new_customers"], cur["existing_customers"] = self._customer_counts(
            company.id, cur_partner_ids, cur_start
        )

        prev_so = self._fetch_so_net(company.id, prev_start, prev_end)
        prev_pos = self._fetch_pos_net(company.id, prev_start, prev_end)
        prev = self._merge_stats(prev_so, prev_pos)
        prev_partner_ids = prev_so["partner_ids"] | prev_pos["partner_ids"]
        prev["new_customers"], prev["existing_customers"] = self._customer_counts(
            company.id, prev_partner_ids, prev_start
        )

        # --- monthly target for the ref_date's month -------------------
        target_data = self._fetch_target(company.id, ref_date)

        # --- branch list (child companies only) ------------------------
        accessible = self.env.companies.filtered(lambda c: c.parent_id) or self.env.company
        branches = [{"id": c.id, "name": c.name} for c in accessible.sorted("name")]

        return {
            "current": cur,
            "previous": prev,
            "target": target_data,
            "branches": branches,
            "selected_company_id": company.id,
            "selected_company_name": company.name,
            "date": ref_date.strftime("%Y-%m-%d"),
            "card_period": card_period,
            "branch_period": branch_period,
            "currency": self._currency_payload(company),
            "branch_comparisons": self._fetch_all_branches_target(ref_date, branch_period),
        }

    # ------------------------------------------------------------------
    # Private helpers
    # ------------------------------------------------------------------

    def _std_date_range(self, ref_date, period):
        """Return (cur_start, cur_end, prev_start, prev_end) as date objects."""
        if period == "today":
            cur_start = cur_end = ref_date
            prev_start = prev_end = ref_date - timedelta(days=1)
        elif period == "this_week":
            # Monday of ref_date's week → ref_date
            monday = ref_date - timedelta(days=ref_date.weekday())
            cur_start, cur_end = monday, ref_date
            span = (cur_end - cur_start).days
            prev_end = monday - timedelta(days=1)
            prev_start = prev_end - timedelta(days=span)
        else:  # this_month
            cur_start = ref_date.replace(day=1)
            cur_end = ref_date
            span = (cur_end - cur_start).days
            prev_end = cur_start - timedelta(days=1)
            prev_start = prev_end - timedelta(days=span)
        return cur_start, cur_end, prev_start, prev_end

    def _fetch_so_net(self, company_id, date_start, date_end):
        """Net Sale Order stats: amount & qty after subtracting returns (credit notes)."""
        SaleOrder = self.env["sale.order"].sudo()
        so_domain = [
            ("company_id", "=", company_id),
            ("state", "in", ["sale", "done"]),
            ("date_order", ">=", str(date_start)),
            ("date_order", "<=", str(date_end) + " 23:59:59"),
        ]
        orders = SaleOrder.search(so_domain)

        gross_amount = sum(orders.mapped("amount_untaxed"))
        gross_qty = sum(
            line.product_uom_qty
            for order in orders
            for line in order.order_line
            if not line.display_type
        )
        order_count = len(orders)
        partner_ids = set(orders.mapped("partner_id").ids) - {False}

        # --- subtract credit notes (returns) linked to these SOs ------
        if orders:
            # Match by invoice_origin (SO name) or by sale_line_ids reverse
            so_names = orders.mapped("name")
            AccountMove = self.env["account.move"].sudo()
            refund_domain = [
                ("company_id", "=", company_id),
                ("move_type", "=", "out_refund"),
                ("state", "=", "posted"),
                ("invoice_date", ">=", str(date_start)),
                ("invoice_date", "<=", str(date_end)),
                ("invoice_origin", "in", so_names),
            ]
            refunds = AccountMove.search(refund_domain)
            return_amount = sum(refunds.mapped("amount_untaxed"))
            # Return qty: sum lines linked to original SO products
            return_qty = sum(
                abs(line.quantity)
                for refund in refunds
                for line in refund.invoice_line_ids
                if line.display_type not in ("line_section", "line_note")
            )
        else:
            return_amount = 0.0
            return_qty = 0.0

        return {
            "amount": round(max(gross_amount - return_amount, 0.0), 2),
            "qty": round(max(gross_qty - return_qty, 0.0), 2),
            "count": order_count,
            "partner_ids": partner_ids,
        }

    def _fetch_pos_net(self, company_id, date_start, date_end):
        """Net POS Order stats: amount & qty after subtracting return orders."""
        PosOrder = self.env["pos.order"].sudo()
        base_domain = [
            ("company_id", "=", company_id),
            ("state", "in", ["done", "invoiced", "paid"]),
            ("date_order", ">=", str(date_start)),
            ("date_order", "<=", str(date_end) + " 23:59:59"),
        ]

        all_pos = PosOrder.search(base_domain)

        # Positive orders = sales, Negative orders / refunds = returns
        sales = all_pos.filtered(lambda o: not o.refunded_order_id and o.amount_total >= 0)
        returns = all_pos.filtered(lambda o: o.refunded_order_id or o.amount_total < 0)

        gross_amount = sum(sales.mapped("amount_total"))
        return_amount = sum(abs(o.amount_total) for o in returns)

        gross_qty = sum(
            line.qty
            for order in sales
            for line in order.lines
        )
        return_qty = sum(
            abs(line.qty)
            for order in returns
            for line in order.lines
        )

        partner_ids = set(sales.mapped("partner_id").ids) - {False}

        return {
            "amount": round(max(gross_amount - return_amount, 0.0), 2),
            "qty": round(max(gross_qty - return_qty, 0.0), 2),
            "count": len(sales),
            "partner_ids": partner_ids,
        }

    def _merge_stats(self, so, pos):
        """Combine SO and POS stats into a single dict with averages."""
        total_amount = round(so["amount"] + pos["amount"], 2)
        total_qty = round(so["qty"] + pos["qty"], 2)
        order_count = so["count"] + pos["count"]
        avg_amount = round(total_amount / order_count, 2) if order_count else 0.0
        avg_qty = round(total_qty / order_count, 2) if order_count else 0.0
        return {
            "total_amount": total_amount,
            "total_qty": total_qty,
            "order_count": order_count,
            "avg_amount": avg_amount,
            "avg_qty": avg_qty,
            # customer counts are filled in by the caller
            "new_customers": 0,
            "existing_customers": 0,
        }

    def _customer_counts(self, company_id, period_partner_ids, period_start):
        """Classify partners as new or existing relative to period_start."""
        if not period_partner_ids:
            return 0, 0

        partner_ids = list(period_partner_ids)

        # Check for any prior confirmed SO before period_start
        SaleOrder = self.env["sale.order"].sudo()
        prior_so = SaleOrder.search([
            ("company_id", "=", company_id),
            ("partner_id", "in", partner_ids),
            ("state", "in", ["sale", "done"]),
            ("date_order", "<", str(period_start)),
        ])
        prior_so_partner_ids = set(prior_so.mapped("partner_id").ids)

        # Check for any prior done POS before period_start
        PosOrder = self.env["pos.order"].sudo()
        prior_pos = PosOrder.search([
            ("company_id", "=", company_id),
            ("partner_id", "in", partner_ids),
            ("state", "in", ["done", "invoiced", "paid"]),
            ("date_order", "<", str(period_start)),
            ("refunded_order_id", "=", False),
            ("amount_total", ">=", 0),
        ])
        prior_pos_partner_ids = set(prior_pos.mapped("partner_id").ids)

        existing_partner_ids = prior_so_partner_ids | prior_pos_partner_ids
        new_partner_ids = period_partner_ids - existing_partner_ids

        return len(new_partner_ids), len(existing_partner_ids & period_partner_ids)

    def _fetch_target(self, company_id, ref_date):
        """Fetch the sale.target record for this company + month and compute achievement."""
        year_str = str(ref_date.year)
        month_str = str(ref_date.month).zfill(2)

        target_rec = self.env["sale.target"].sudo().search([
            ("company_id", "=", company_id),
            ("period_year", "=", year_str),
            ("period_month", "=", month_str),
        ], limit=1)

        target_amount = target_rec.target_amount if target_rec else 0.0

        # Achievement = net sales for the full calendar month up to today
        month_start = ref_date.replace(day=1)
        month_end = ref_date

        so_stats = self._fetch_so_net(company_id, month_start, month_end)
        pos_stats = self._fetch_pos_net(company_id, month_start, month_end)
        achievement = round(so_stats["amount"] + pos_stats["amount"], 2)

        pct = round((achievement / target_amount * 100), 2) if target_amount else 0.0

        return {
            "target_amount": round(target_amount, 2),
            "achievement_amount": achievement,
            "achievement_percentage": pct,
        }

    def _fetch_all_branches_target(self, ref_date, branch_period="monthly"):
        """Return target vs achievement for every accessible child branch."""
        accessible = self.env.companies.filtered(lambda c: c.parent_id)
        if not accessible:
            return []

        if branch_period == "weekly":
            date_start = ref_date - timedelta(days=ref_date.weekday())
        else:
            date_start = ref_date.replace(day=1)
        date_end = ref_date

        result = []
        for company in accessible.sorted("name"):
            target_rec = self.env["sale.target"].sudo().search([
                ("company_id", "=", company.id),
                ("period_year", "=", str(ref_date.year)),
                ("period_month", "=", str(ref_date.month).zfill(2)),
            ], limit=1)
            target_amount = round(target_rec.target_amount, 2) if target_rec else 0.0

            so = self._fetch_so_net(company.id, date_start, date_end)
            pos = self._fetch_pos_net(company.id, date_start, date_end)
            achievement = round(so["amount"] + pos["amount"], 2)
            pct = round((achievement / target_amount * 100), 2) if target_amount else 0.0

            result.append({
                "id": company.id,
                "name": company.name,
                "target_amount": target_amount,
                "achievement_amount": achievement,
                "achievement_percentage": pct,
            })
        return result

    def _currency_payload(self, company):
        """Serialize currency info for the frontend."""
        currency = company.currency_id
        return {
            "id": currency.id,
            "name": currency.name,
            "symbol": currency.symbol,
            "position": currency.position,
            "decimal_places": currency.decimal_places,
        }
