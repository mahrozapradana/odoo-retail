/** @odoo-module **/

import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { Component, onWillStart, useState } from "@odoo/owl";

export class ThinqSaleTargetDashboard extends Component {
    static template = "thinq_sale_target.SaleTargetDashboard";
    static props = ["action", "actionId", "className", "updateActionState", "globalState?"];

    setup() {
        this.orm = useService("orm");
        this.actionService = useService("action");

        // Build today's date string in YYYY-MM-DD (local timezone, not UTC)
        const now = new Date();
        const pad = n => String(n).padStart(2, "0");
        const todayStr = `${now.getFullYear()}-${pad(now.getMonth() + 1)}-${pad(now.getDate())}`;

        this.state = useState({
            loading: true,
            date: todayStr,
            companyId: "",
            cardPeriod: "this_month",  // today | this_week | this_month
            branchPeriod: "monthly",  // monthly | weekly
            data: null,
        });

        onWillStart(async () => {
            await this.loadData();
        });
    }

    // ------------------------------------------------------------------
    // Data loading
    // ------------------------------------------------------------------

    async loadData() {
        this.state.loading = true;
        this.state.data = await this.orm.call(
            "sale.target",
            "get_sale_target_dashboard_data",
            [],
            {
                date: this.state.date || false,
                company_id: this.state.companyId ? Number(this.state.companyId) : false,
                card_period: this.state.cardPeriod,
                branch_period: this.state.branchPeriod,
            }
        );
        // Sync selected company back (in case it defaulted on the server)
        if (this.state.data && this.state.data.selected_company_id) {
            this.state.companyId = String(this.state.data.selected_company_id);
        }
        this.state.loading = false;
    }

    // ------------------------------------------------------------------
    // Event handlers
    // ------------------------------------------------------------------

    async onDateChange(ev) {
        this.state.date = ev.target.value;
        await this.loadData();
    }

    async onCompanyChange(ev) {
        this.state.companyId = ev.target.value;
        await this.loadData();
    }

    async setCardPeriod(period) {
        if (this.state.cardPeriod === period) return;
        this.state.cardPeriod = period;
        await this.loadData();
    }

    _toUtcDatetime(dateStr, isEnd = false) {
        const [y, m, d] = dateStr.split("-").map(Number);
        const local = isEnd
            ? new Date(y, m - 1, d, 23, 59, 59)
            : new Date(y, m - 1, d, 0, 0, 0);
        const pad = n => String(n).padStart(2, "0");
        return `${local.getUTCFullYear()}-${pad(local.getUTCMonth() + 1)}-${pad(local.getUTCDate())} ${pad(local.getUTCHours())}:${pad(local.getUTCMinutes())}:${pad(local.getUTCSeconds())}`;
    }

    _getCardDateRange() {
        const ref = new Date(this.state.date);
        const pad = n => String(n).padStart(2, "0");
        const fmt = d => `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
        if (this.state.cardPeriod === "today") {
            return [this.state.date, this.state.date];
        } else if (this.state.cardPeriod === "this_week") {
            const dow = ref.getDay();
            const diff = dow === 0 ? -6 : 1 - dow;
            const mon = new Date(ref);
            mon.setDate(ref.getDate() + diff);
            return [fmt(mon), this.state.date];
        } else {
            return [this.state.date.slice(0, 8) + "01", this.state.date];
        }
    }

    openKpiDetail(groupByPartner = false) {
        const [dateStart, dateEnd] = this._getCardDateRange();
        const companyId = Number(this.state.companyId) || this.state.data?.selected_company_id;
        const domain = [
            ["company_id", "=", companyId],
            ["state", "in", ["sale", "done", "invoiced", "paid"]],
            ["date", ">=", this._toUtcDatetime(dateStart)],
            ["date", "<=", this._toUtcDatetime(dateEnd, true)],
        ];
        const ctx = groupByPartner
            ? { pivot_measures: ["price_total"], pivot_column_groupby: [], pivot_row_groupby: ["partner_id"], search_default_group_by_date: 1 }
            : { pivot_measures: ["price_total"], pivot_column_groupby: [], pivot_row_groupby: ["date", "name"], search_default_group_by_date: 1 };
        this.actionService.doAction({
            type: "ir.actions.act_window",
            name: "Sales Analysis",
            res_model: "sale.report",
            view_mode: "pivot,list",
            views: [[false, "pivot"], [false, "list"]],
            domain,
            context: ctx,
        });
    }

    openProductBreakdown() {
        const [dateStart, dateEnd] = this._getCardDateRange();
        const companyId = Number(this.state.companyId) || this.state.data?.selected_company_id;
        this.actionService.doAction({
            type: "ir.actions.act_window",
            name: "Items by Product",
            res_model: "sale.report",
            view_mode: "pivot,list",
            views: [[false, "pivot"], [false, "list"]],
            domain: [
                ["company_id", "=", companyId],
                ["state", "in", ["sale", "done", "invoiced", "paid"]],
                ["date", ">=", this._toUtcDatetime(dateStart)],
                ["date", "<=", this._toUtcDatetime(dateEnd, true)],
            ],
            context: {
                search_default_group_by_date: 1,
                search_default_group_by_product_tmpl_id: 2
            }
        });
    }

    async setBranchPeriod(period) {
        if (this.state.branchPeriod === period) return;
        this.state.branchPeriod = period;
        await this.loadData();
    }

    // ------------------------------------------------------------------
    // Formatting helpers
    // ------------------------------------------------------------------

    get currencyCode() {
        return this.state.data?.currency?.name || "IDR";
    }

    formatCurrency(value) {
        return new Intl.NumberFormat(undefined, {
            style: "currency",
            currency: this.currencyCode,
            maximumFractionDigits: 0,
        }).format(value || 0);
    }

    formatNumber(value, decimals = 2) {
        return Number(value || 0).toLocaleString(undefined, {
            minimumFractionDigits: decimals,
            maximumFractionDigits: decimals,
        });
    }

    // ------------------------------------------------------------------
    // % change helpers
    // ------------------------------------------------------------------

    /**
     * Returns the percentage change between current and previous values.
     * Returns null when previous is zero or not meaningful.
     */
    percentChange(current, previous) {
        const cur = Number(current || 0);
        const prev = Number(previous || 0);
        if (!prev) return null;
        return Math.round(((cur - prev) / prev) * 1000) / 10; // 1 decimal
    }

    isPositive(pct) {
        return pct !== null && pct > 0;
    }

    isNegative(pct) {
        return pct !== null && pct < 0;
    }

    formatPct(pct) {
        if (pct === null) return "";
        const abs = Math.abs(pct);
        return `${abs.toFixed(1)}%`;
    }

    // ------------------------------------------------------------------
    // Shortcut getters for template convenience
    // ------------------------------------------------------------------

    get current() {
        return this.state.data?.current || {};
    }

    get previous() {
        return this.state.data?.previous || {};
    }

    get target() {
        return this.state.data?.target || {};
    }

    get pctTotalAmount() {
        return this.percentChange(this.current.total_amount, this.previous.total_amount);
    }

    get pctTotalQty() {
        return this.percentChange(this.current.total_qty, this.previous.total_qty);
    }

    get pctAvgAmount() {
        return this.percentChange(this.current.avg_amount, this.previous.avg_amount);
    }

    get pctAvgQty() {
        return this.percentChange(this.current.avg_qty, this.previous.avg_qty);
    }

    get pctNewCustomers() {
        return this.percentChange(this.current.new_customers, this.previous.new_customers);
    }

    get pctExistingCustomers() {
        return this.percentChange(this.current.existing_customers, this.previous.existing_customers);
    }

    get periodLabel() {
        const labels = {
            today: "Today",
            this_week: "This Week",
            this_month: "This Month",
        };
        return labels[this.state.cardPeriod] || "Today";
    }

    get targetProgressWidth() {
        const pct = this.target.achievement_percentage || 0;
        return `${Math.min(pct, 100)}%`;
    }

    get branchComparisons() {
        return this.state.data?.branch_comparisons || [];
    }

    branchBarWidth(pct) {
        return `${Math.min(pct || 0, 100)}%`;
    }

    branchBarClass(pct) {
        const p = pct || 0;
        if (p >= 100) return "o_thinq_st_bc_fill green";
        if (p >= 75)  return "o_thinq_st_bc_fill blue";
        if (p >= 50)  return "o_thinq_st_bc_fill orange";
        return "o_thinq_st_bc_fill red";
    }
}

registry.category("actions").add("thinq_sale_target_dashboard", ThinqSaleTargetDashboard);
