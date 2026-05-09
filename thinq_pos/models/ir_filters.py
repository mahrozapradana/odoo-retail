from odoo import api, models


class IrFilters(models.Model):
    _inherit = "ir.filters"

    _POS_REPORT_MODELS = {"pos.order", "pos.order.report"}

    def _is_restricted_store_user(self):
        """Return True for store-level POS users (non-managers)."""
        user = self.env.user
        return (
            user.has_group("point_of_sale.group_pos_user")
            and not user.has_group("point_of_sale.group_pos_manager")
        )

    def _safe_action_model(self, action_id):
        if not action_id:
            return False
        action = self.env["ir.actions.act_window"].browse(action_id)
        return action.res_model if action.exists() else False

    def _should_block_pos_favorite(self, model_names):
        if isinstance(model_names, str):
            model_names = [model_names]
        if not self._is_restricted_store_user():
            return False
        return any(
            model_name in self._POS_REPORT_MODELS
            for model_name in model_names
            if model_name
        )

    def _get_models_from_vals(self, vals_list):
        model_names = []
        for vals in vals_list:
            model_name = vals.get("model_id")
            if not model_name:
                model_name = self._safe_action_model(vals.get("action_id"))
            model_names.append(model_name)
        return model_names

    def _get_model_from_record(self, record):
        """Return model name for an existing filter record."""
        return record.model_id or self._safe_action_model(record.action_id.id)

    @api.model_create_multi
    def create(self, vals_list):
        model_names = self._get_models_from_vals(vals_list)
        allowed_vals = [
            vals
            for vals, model_name in zip(vals_list, model_names)
            if not self._should_block_pos_favorite(model_name)
        ]
        if not allowed_vals:
            return self.browse()
        return super().create(allowed_vals)

    def unlink(self):
        allowed_records = self.filtered(
            lambda rec: not self._should_block_pos_favorite(
                self._get_model_from_record(rec)
            )
        )
        if allowed_records:
            super(IrFilters, allowed_records).unlink()
        return True
