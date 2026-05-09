import logging
import time
from odoo import api, fields, models
from ..utils import seconds_until_next_midnight

_logger = logging.getLogger(__name__)


class AuthJWTValidator(models.Model):
    _inherit = 'auth.jwt.validator'

    user_id_strategy = fields.Selection(
        selection_add=[("from_partner", "From Partner Record")],
        ondelete={"from_partner": "cascade"}
    )

    def _get_uid(self, payload):
        if self.user_id_strategy != "from_partner":
            return super()._get_uid(payload)

        partner_id = self._get_partner_id(payload)
        if not partner_id:
            _logger.warning(
                "Partner Id Strategy '%s' did not find a partner. "
                "Cannot proceed with User Id Strategy 'from_partner'.",
                self.partner_id_strategy
            )
            return
        return self.env["res.users"].search([("partner_id", "=", partner_id)]).id

    def _get_partner_id(self, payload):
        partner_id = super()._get_partner_id(payload)
        if not partner_id:
            if self.partner_id_strategy == "email":
                email = payload.get("email")
                if not email:
                    _logger.debug("JWT payload does not have an email claim")
                    return
                user = self.env["res.users"].search([("login", "=", email)])
                if len(user) != 1:
                    _logger.debug("%d users found for email %s", len(user), email)
                    return
                return user.partner_id.id
        return partner_id

    def generate_access_token(self, user):
        self.ensure_one()

        payload = {
            "aud": self.audience,
            "iss": self.issuer,
            "iat": int(time.time()),
            "email": user.login,
        }
        expires_in = seconds_until_next_midnight(user.tz)  # seconds left in the day

        return self._encode(payload, self.secret_key, expires_in)
