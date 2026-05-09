# -*- coding: utf-8 -*-
import logging
from ast import literal_eval

from lxml import etree

from odoo import models, fields, api, _
from odoo.exceptions import UserError, ValidationError
from odoo.tools.misc import frozendict

from odoo.addons.base_tier_validation.models.tier_validation import _merge_view_fields

_logger = logging.getLogger(__name__)


class TierValidation(models.AbstractModel):
    _inherit = 'tier.validation'
    _tier_validation_manual_config = False

    validation_history_ids = fields.One2many(
        comodel_name="tier.validation.history",
        inverse_name="res_id",
        string="Validation Histories",
        domain=lambda self: [("model", "=", self._name)],
        auto_join=True,
    )

    def action_open_validation_history(self):
        """Open the validation history for the current record."""
        self.ensure_one()
        action = self.env["ir.actions.actions"]._for_xml_id(
            "ork_validation_flow.action_window_tier_validation_history"
        )
        action['domain'] = [
            ('model', '=', self._name),
            ('res_id', '=', self.id)
        ]
        action['context'] = {
            'default_model': self._name,
            'default_res_id': self.id,
        }
        return action

    def _add_tier_validation_histories(self, node, params):
        str_element = self.env["ir.qweb"]._render(
            "ork_validation_flow.tier_validation_histories", params
        )
        new_node = etree.fromstring(str_element)  # pyright: ignore[reportAttributeAccessIssue]
        return new_node

    # def _get_tier_validation_readonly_domain(self):  # TODO: consider to implement this
    #     # Only readonly when there are pending or waiting reviews
    #     return "validation_status in ['waiting', 'pending']"

    @api.model
    def get_view(self, view_id=None, view_type="form", **options):
        res = super().get_view(view_id=view_id, view_type=view_type, **options)
        View = self.env["ir.ui.view"]
        if view_type == "form" and not self._tier_validation_manual_config:
            doc = etree.XML(res["arch"])  # pyright: ignore[reportAttributeAccessIssue]
            params = {}
            all_models = res["models"].copy()  # {modelname(str) ➔ fields(tuple)}
            for node in doc.xpath("/form/sheet"):
                # _add_tier_validation_histories process
                new_node = self._add_tier_validation_histories(node, params)
                new_arch, new_models = View.postprocess_and_fields(new_node, self._name)
                new_node = etree.fromstring(new_arch)  # pyright: ignore[reportAttributeAccessIssue]
                node.append(new_node)
                _merge_view_fields(all_models, new_models)
            res["arch"] = etree.tostring(doc)  # pyright: ignore[reportAttributeAccessIssue]
            res["models"] = frozendict(all_models)
        return res

    def evaluate_tier(self, tier):
        if tier.definition_domain:
            domain = literal_eval(tier.definition_domain)
            return self.filtered_domain(domain)
        else:
            return self

    def _get_tiers_filtered_by_creator(self, tier_definitions):
        """
        Return only tiers that should be requested from other users,
        skipping tiers up to and including the first one where the creator is a reviewer.
        """
        tier_definitions = tier_definitions.sorted("sequence")
        doc_creator = self.create_uid
        skip_until_sequence = None
        for tier in tier_definitions:
            if tier.review_type == "individual":
                # Check if the doc creator is the individual reviewer
                if tier.reviewer_id == doc_creator:
                    skip_until_sequence = tier.sequence
                    break  # Found first tier where creator is reviewer → stop here
            if tier.review_type == "group":
                group_external_id = tier.reviewer_group_id.get_external_id().get(tier.reviewer_group_id.id)
                if group_external_id:
                    if doc_creator.has_group(group_external_id):
                        skip_until_sequence = tier.sequence
                        break
                else:
                    # Fallback: check group membership directly
                    if tier.reviewer_group_id.id in doc_creator.groups_id.ids:
                        skip_until_sequence = tier.sequence
                        break
        # Keep only tiers that come AFTER (i.e., with lower sequence)
        if skip_until_sequence is not None:
            tier_definitions = tier_definitions.filtered(lambda t: t.sequence < skip_until_sequence)
        return tier_definitions

    def request_validation(self):
        td_obj = self.env["tier.definition"]
        tr_obj = self.env["tier.review"]
        vals_list = []
        for rec in self:
            if rec._check_state_from_condition() and rec.need_validation:
                tier_definitions = td_obj.search(
                    [
                        ("model", "=", self._name),
                        ("company_id", "in", [False] + rec._get_company().ids),
                    ],
                    order="sequence desc",  # sortir dari level terendah (pertama) ke tertinggi (terakhir)
                )

                # if the doc creator is one of the reviewers in definitions, check available tiers after him
                tier_definitions = rec._get_tiers_filtered_by_creator(
                    tier_definitions).sorted('sequence', reverse=True)

                # Get the maximum sequence from existing reviews to continue numbering for multi-flow
                max_sequence = max(rec.review_ids.mapped('sequence'), default=0)
                sequence = max_sequence

                for td in tier_definitions:
                    if self.evaluate_tier_state(td) and self.evaluate_tier(td):
                        sequence += 1
                        vals_list.append(rec._prepare_tier_review_vals(td, sequence))
        created_trs = tr_obj.create(vals_list)
        if any(self.mapped("can_review")):
            self._update_counter({"review_created": True})
        self._notify_review_requested(created_trs)
        return created_trs

    def _get_applicable_reviews(self, flow_id=None):
        """
        Get reviews that are applicable to the current document state.
        Filters reviews by checking if their definitions match current state and domain conditions.

        Returns:
            tier.review recordset: Reviews whose definitions are applicable to current state
        """
        self.ensure_one()
        applicable_reviews = self.env['tier.review']

        target_reviews = self.review_ids
        if flow_id:
            # Filter reviews where the definition's M2M 'flow_ids' contains our flow
            target_reviews = target_reviews.filtered(
                lambda r: flow_id == r.definition_id.flow_id
            )

        for review in target_reviews:
            definition = review.definition_id
            # Check if definition matches current state and domain conditions
            if self.evaluate_tier_state(definition) and self.evaluate_tier(definition):
                applicable_reviews |= review

        return applicable_reviews

    def restart_validation(self):
        """
        Open wizard to restart validation for applicable reviews based on current state.
        Only restarts reviews whose definitions match the current document state.
        Preserves reviews from other validation flows.
        """
        self.ensure_one()

        # Get reviews applicable to current state
        applicable_reviews = self._get_applicable_reviews()

        # If no applicable reviews, raise error suggesting to reset document
        if not applicable_reviews:
            raise UserError(_(
                'No reviews are applicable to the current document state.\n\n'
                'The existing reviews may be from a previous validation flow that is no longer relevant. '
                'Please consider resetting the document to its initial state to re-evaluate all validation flows.'
            ))

        # Open wizard with applicable reviews
        return {
            'type': 'ir.actions.act_window',
            'name': _('Restart Validation'),
            'res_model': 'wiz.validation.restart',
            'view_mode': 'form',
            'target': 'new',
            'context': {
                'default_res_id': self.id,
                'default_res_model': self._name,
                'default_review_ids': [(6, 0, applicable_reviews.ids)],
            },
        }

    def _restart_validation(self, reviews_to_delete):
        """
        Internal method to actually restart validation by deleting specified reviews.
        Called from the restart validation wizard after user confirmation.

        Args:
            reviews_to_delete: tier.review recordset to be deleted
        """
        self.ensure_one()

        if not reviews_to_delete:
            return

        partners_to_notify_ids = False

        # Get state information using the _get_state_information method
        state_info = self._get_state_information()
        state_field = state_info['state_field']
        state_from = state_info['state_from']

        if getattr(self, state_field) in state_from:
            to_update_counter = (
                reviews_to_delete.filtered(
                    lambda a: a.status in ("waiting", "pending")
                )
                and True
                or False
            )
            reviews_to_notify = reviews_to_delete.filtered(
                lambda r: r.definition_id.notify_on_restarted
            )
            if reviews_to_notify:
                partners_to_notify_ids = (
                    reviews_to_notify.mapped("reviewer_ids")
                    .mapped("partner_id")
                    .ids
                )
            reviews_to_delete.unlink()
            if to_update_counter:
                self._update_counter({"review_deleted": True})

        if partners_to_notify_ids:
            subscribe = "message_subscribe"
            if hasattr(self, subscribe):
                getattr(self, subscribe)(
                    partner_ids=partners_to_notify_ids)
            self._notify_restarted_review()

    def _server_action_tier(self, reviews, status):
        next_review = self._get_next_review()
        if next_review:
            reviews = self.env['tier.review']  # don't trigger action if this is not the last review
        elif status == "approved":
            reviews = self._get_last_approved_review()
        super()._server_action_tier(reviews, status)

    def _get_next_review(self):
        self.ensure_one()
        if not self.review_ids:
            return self.review_ids

        # Get the next review that is not done
        next_reviews = self.review_ids.filtered(
            lambda r: r.status not in ['approved', 'rejected'])
        return next_reviews and next_reviews.sorted('sequence')[0]

    def _get_last_approved_review(self):
        self.ensure_one()
        if not self.review_ids:
            return self.review_ids

        # Get the last review that is approved
        last_approved_reviews = self.review_ids.filtered(
            lambda r: r.status == 'approved')
        return last_approved_reviews and last_approved_reviews.sorted('reviewed_date', reverse=True)[0]

    def evaluate_tier_state(self, tier):
        # pyright: ignore[reportAttributeAccessIssue]
        if tier.state_field not in self._fields:
            return self.env[self._name]  # pyright: ignore[reportArgumentType]

        current_state_value = self._tier_validation_get_current_state_value()
        state_from = tier.state_from.split(
            ",") if tier.state_from else ["draft"]
        if current_state_value not in [state.strip() for state in state_from]:
            return self.env[self._name]  # pyright: ignore[reportArgumentType]

        return self

    def _get_state_information(self):
        """
        Determine the state transition settings and current tier for this record.

        Priority for selecting the tier.definition:
        1. Use the next pending review (self._get_next_review()) if it exists.
        2. Otherwise, use the last approved review (self._get_last_approved_review()),
            unless the context flag 'post_validation' is truthy.
        3. If neither of the above applies, search all tier.definition records
            for this model and company, excluding any definitions already reviewed,
            and pick the first one whose conditions pass evaluate_tier_state() and
            evaluate_tier().

        Returns:
            dict: {
                'state_field':        (str)  Field name to watch,
                'state_from':         (list) Allowed source state values,
                'state_to':           (list) Allowed target state values,
                'state_cancel':       (str)  Cancellation state value,
                'next_review':        (recordset) Next pending tier.review or False,
                'last_approved_review': (recordset) Last approved tier.review or False,
                'tier':               (record) The chosen tier.definition or False,
            }
        """
        self.ensure_one()
        ctx = self.env.context

        # 1) Fetch reviews
        next_review = self._get_next_review()
        last_approved = self._get_last_approved_review()
        post_validation = bool(ctx.get('post_validation'))

        # 2) Start with model defaults
        result = {
            'state_field': self._state_field,
            'state_from': [],
            'state_to': [],
            'state_cancel': self._cancel_state,
            'next_review': next_review,
            'last_approved_review': last_approved,
            'tier': False,
        }

        # 3) Determine tier by priority
        if next_review:
            tier = next_review.definition_id
        elif last_approved and not post_validation:
            # Check if last_approved definition is still relevant to current state
            last_tier = last_approved.definition_id
            # If current state matches the definition's state_from, use it
            if self.evaluate_tier_state(last_tier) and self.evaluate_tier(last_tier):
                tier = last_tier
            else:
                # Current state doesn't match last approved definition, search for new one
                tier = False
        else:
            tier = False

        # 4) Fallback: search and exclude already-reviewed definitions if no tier found
        if not tier:
            reviewed_def_ids = self.review_ids.mapped('definition_id').ids
            domain = [
                ('model', '=', self._name),
                ('company_id', 'in', [False] + self._get_company().ids),
                ('flow_id', '!=', False),
                ('id', 'not in', reviewed_def_ids),
            ]
            candidates = self.env['tier.definition'].search(
                domain, order='sequence desc')
            for td in candidates:
                if self.evaluate_tier_state(td) and self.evaluate_tier(td):
                    tier = td
                    break

        if not tier and last_approved and post_validation:
            # If no tier is found and we are in post-validation, use the last approved review
            tier = last_approved.definition_id

        result['tier'] = tier

        # 5) Override defaults from the chosen tier.definition
        if tier:
            if tier.state_field:
                result['state_field'] = tier.state_field.strip()
            if tier.state_from:
                result['state_from'] = [s.strip()
                                        for s in tier.state_from.split(',')]
            if tier.state_to:
                result['state_to'] = [s.strip()
                                      for s in tier.state_to.split(',')]
            if tier.state_cancel:
                result['state_cancel'] = tier.state_cancel.strip()

        return result

    def _compute_need_validation(self):
        for rec in self:
            if isinstance(rec.id, models.NewId):
                rec.need_validation = False
                continue

            # Check if there are any pending reviews (not done yet)
            has_pending_reviews = rec.review_ids.filtered(
                lambda r: r.status not in ['approved', 'rejected']
            )

            if has_pending_reviews:
                # Don't need new validation while reviews are pending
                rec.need_validation = False
                continue

            # Get all tier definitions
            tiers = (
                self.env["tier.definition"]
                .with_context(active_test=True)
                .search(
                    [
                        ("model", "=", self._name),
                        ("company_id", "in", [False] + rec._get_company().ids),
                    ]
                )
            )
            # if the doc creator is one of the reviewers in definitions, check available tiers after him
            tiers = rec._get_tiers_filtered_by_creator(tiers)

            # Get already reviewed definition ids
            reviewed_def_ids = rec.review_ids.mapped('definition_id').ids

            # Check if there's a valid tier that matches current state
            # and is NOT already reviewed
            valid_new_tier = False
            for tier in tiers:
                if tier.id not in reviewed_def_ids:
                    if rec.evaluate_tier_state(tier) and rec.evaluate_tier(tier):
                        valid_new_tier = True
                        break

            rec.need_validation = (
                valid_new_tier and rec._check_state_from_condition()
            )

    def _compute_hide_reviews(self):
        for rec in self:
            state_info = rec._get_state_information()
            state_field = state_info['state_field']
            state_from = state_info['state_from']
            rec.hide_reviews = rec[state_field] not in state_from

    def _check_tier_state_transition(self, vals):
        """
        Check we are in origin state and not destination state
        """
        self.ensure_one()

        if not self.review_ids:
            return super()._check_tier_state_transition(vals)

        state_info = self._get_state_information()
        state_from = state_info['state_from']
        state_to = state_info['state_to']
        state_cancel = state_info['state_cancel']
        state_field = state_info['state_field']

        return getattr(self, state_field) in state_from and vals.get(
            state_field
        ) not in (state_to + [state_cancel])

    def _check_state_from_condition(self):
        """Check if the current state is in allowed 'from' states using state information from tier definition."""
        # Skip check if explicitly requested in context
        if self.env.context.get("skip_check_state_condition"):
            return True

        # Get state information from current tier definition
        state_info = self._get_state_information()
        state_field = state_info['state_field']
        state_from = state_info['state_from']

        # Check if state field exists and current state is in allowed 'from' states
        current_state_value = self._tier_validation_get_current_state_value()
        if self._context.get('post_validation'):
            # If post-validation, use the state value of current record after validation
            current_state_value = getattr(self, state_field)
        return (
            state_field in self._fields
            and current_state_value in state_from
        )

    def _check_state_conditions(self, vals):
        """Check if state conditions are met using state information from tier definition."""
        self.ensure_one()

        # Get state information from current tier definition
        state_info = self._get_state_information()
        state_field = state_info['state_field']
        state_to = state_info['state_to']

        return (
            self._check_state_from_condition()
            and vals.get(state_field) in state_to
        )

    def _allow_to_remove_reviews(self, values):
        """
        Decide whether all existing reviews should be cleared based on a state change.

        This uses the dynamic state configuration from _get_state_information():
        - If the record is being moved into the “cancel” state, clear reviews.
        - If the record is being reset to one of the “from” states, and it wasn't
            already in a “from” state, clear reviews.

        Args:
            values (dict): the incoming write values

        Returns:
            bool: True if reviews should be removed, False otherwise
        """
        self.ensure_one()

        # 1) Fetch the dynamic state settings
        info = self._get_state_information()
        state_field = info['state_field']
        from_states = info['state_from'] if isinstance(
            info['state_from'], (list, tuple)) else [info['state_from']]
        cancel_state = info['state_cancel']

        # 2) Determine the new state value
        state_to = values.get(state_field)
        if not state_to:
            return False

        # 3) If moving into the cancel state, we must clear reviews
        if state_to == cancel_state:
            return True

        # 4) If moving back into any “from” state, and we weren’t already there, clear reviews
        current_state = self._tier_validation_get_current_state_value()
        if state_to in from_states and current_state not in from_states:
            return True

        return False

    def _add_comment(self, validate_reject, reviews):
        definition = reviews.definition_id
        if validate_reject == "validate":
            if definition.comment_on_validate:
                return super()._add_comment(validate_reject, reviews)
            else:
                self._validate_tier(reviews)
                self._update_counter({"review_deleted": True})
        elif validate_reject == "reject":
            if definition.comment_on_reject:
                return super()._add_comment(validate_reject, reviews)
            else:
                self._rejected_tier(reviews)
                self._update_counter({"review_deleted": True})
        else:
            raise UserError(_("Invalid action: %s") % validate_reject)
