# -*- coding: utf-8 -*-
from odoo import models, fields, api, _


class TierDefinitionFlow(models.Model):
    _name = 'tier.definition.flow'
    _description = 'TierDefinitionFlow'
    _sql_constraints = [
        ('code_unique', 'unique(code)', 'The Technical Code must be unique!')
    ]

    name = fields.Char(string='Name', required=True)
    code = fields.Char(
        string="Technical Code",
        required=True,
        copy=False,
        help="Used by server actions to identify logic (e.g., 'SO_CANCEL')"
    )
    description = fields.Text(string='Description')
    active = fields.Boolean(default=True)
    model_id = fields.Many2one(
        comodel_name="ir.model",
        string="Referenced Model",
        domain=lambda self: [("model", "in", self.env['tier.definition']._get_tier_validation_model_names())],
    )
    model = fields.Char(related="model_id.model", index=True, store=True)
    state_field_id = fields.Many2one(comodel_name="ir.model.fields", string="State Field")
    state_field = fields.Char(related="state_field_id.name", index=False, store=True)
    state_cancel = fields.Char(string='State Cancel', required=True, default='cancel')
    # definition_ids = fields.Many2many(  # NOTE: old implementation
    #     comodel_name="tier.definition",
    #     relation="tier_definition_flow_rel",
    #     column1="flow_id",
    #     column2="definition_id",
    #     context={'active_test': False}
    # )
    definition_ids = fields.One2many(comodel_name="tier.definition", inverse_name="flow_id", string="Tier Definitions", context={'active_test': False})
    server_action_ids = fields.Many2many(
        comodel_name="ir.actions.server",
        relation="tier_definition_flow_server_action_rel",
        column1="flow_id",
        column2="server_action_id",
        string="Server Actions",
    )

    def copy_data(self, default=None):
        default = dict(default or {})
        vals_list = super().copy_data(default=default)
        if default.get('name'):
            return vals_list
        return [dict(vals, name=self.env._("%s (copy)", flow.name)) for flow, vals in zip(self, vals_list)]
