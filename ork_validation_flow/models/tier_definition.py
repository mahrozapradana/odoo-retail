# -*- coding: utf-8 -*-
from odoo import models, fields, api, _


class TierDefinition(models.Model):
    _inherit = 'tier.definition'

    active = fields.Boolean(default=False, copy=False)
    review_type = fields.Selection(
        selection_add=[('multiple', 'Specific multiple users')],
        ondelete={'multiple': 'set default'}
    )
    reviewer_ids = fields.Many2many(
        comodel_name='res.users',
        string='Reviewers',
        help='Users that can approve or reject the tier validation.',
    )
    # flow_ids = fields.Many2many(  # NOTE: old implementation
    #     comodel_name="tier.definition.flow",
    #     relation="tier_definition_flow_rel",
    #     column1="definition_id",
    #     column2="flow_id",
    #     string="Flows",
    #     copy=False,
    # )
    flow_id = fields.Many2one(comodel_name="tier.definition.flow", string="Definition Flow",
                              required=False, ondelete="restrict", index=True)
    state_field = fields.Char(related="flow_id.state_field_id.name", index=True, store=True)
    state_from = fields.Char(string='State From', required=False)
    state_to = fields.Char(string='State To', required=False)
    state_cancel = fields.Char(related="flow_id.state_cancel", store=True)
    comment_on_validate = fields.Boolean(default=True, string="Comment on Validate")
    comment_on_reject = fields.Boolean(default=True, string="Comment on Reject")
    available_server_action_ids = fields.Many2many(
        comodel_name="ir.actions.server",
        string="Available Server Actions",
        compute="_compute_available_server_action_ids",
        compute_sudo=True,
        store=False,
    )

    @api.onchange('review_type')
    def onchange_review_type(self):
        res = super().onchange_review_type()
        self.reviewer_ids = None
        return res

    @api.depends('flow_id', 'flow_id.server_action_ids')
    def _compute_available_server_action_ids(self):
        """Compute server actions from related flow's server actions."""
        for record in self:
            if record.flow_id:
                server_actions = record.flow_id.mapped('server_action_ids')
                record.available_server_action_ids = [(6, 0, server_actions.ids)] if server_actions else [(5, 0, 0)]
            else:
                record.available_server_action_ids = [(5, 0, 0)]

    def copy_existing_definition(self):
        return {
            'type': 'ir.actions.act_window',
            'name': _('Select Definitions to Copy'),
            'res_model': 'tier.definition',
            'view_mode': 'list,form',
            'domain': [('model', '=', self._context.get('model_name', False))],
            'context': {
                'flow_id': self.env.context["flow_id"],
                'list_view_ref': 'ork_validation_flow.tree_tier_definition_copyto_flow',
            }
        }

    def copy_to_flow(self):
        if 'flow_id' in self.env.context:
            flow_id = self.env.context.get('flow_id')
            for definition in self:
                definition.copy({'flow_id': flow_id, 'name': f'{definition.name} (Copy)'})
            return {
                'view_mode': 'form',
                'res_model': 'tier.definition.flow',
                'views': [(False, 'form')],
                'type': 'ir.actions.act_window',
                'res_id': flow_id,
            }

    @api.model
    def _get_tier_validation_model_names(self):
        """Get all model names that inherit from tier.validation automatically."""
        res = super()._get_tier_validation_model_names()

        # Dynamically find all models that inherit from tier.validation
        tier_validation_models = []
        for model_name in self.env.registry:
            try:
                model_class = self.env.registry[model_name]

                # Check if model inherits from tier.validation using _inherit_module
                inherit_module_attr = getattr(model_class, '_inherit_module') or {}
                inherits_tier_validation = 'tier.validation' in inherit_module_attr

                if inherits_tier_validation and model_name != 'tier.validation':
                    tier_validation_models.append(model_name)

            except Exception as e:
                # Skip any models that might cause issues during introspection
                continue

        res.extend(tier_validation_models)
        return res
