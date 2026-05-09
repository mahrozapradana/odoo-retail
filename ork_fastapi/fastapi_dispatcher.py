from odoo.http import _dispatchers
from odoo.addons.fastapi.fastapi_dispatcher import FastApiDispatcher as FastApiDispatcherOrigin
from odoo.http import request

from .error_handlers import custom_convert_exception_to_status_body


class FastApiDispatcher(_dispatchers.get("fastapi", FastApiDispatcherOrigin)):
    routing_type = "fastapi"

    VERBOSE_API_ERROR_GROUP = 'ork_fastapi.group_fastapi_verbose_error'

    def handle_error(self, exc):
        verbose_api_error = self._is_verbose_error_enabled()
        headers = getattr(exc, "headers", None)

        # Pass verbose flag to error handler
        status_code, body = custom_convert_exception_to_status_body(
            exc,
            verbose=verbose_api_error
        )

        return self.request.make_json_response(
            body,
            status=status_code,
            headers=headers
        )

    def _is_verbose_error_enabled(self):
        """Check if user has permission to see detailed errors"""
        try:
            auth = request.httprequest.headers.get("Authorization")
            if auth and auth.startswith("Bearer "):
                access_token = auth[len("Bearer "):].strip()

                # Get JWT validator and decode token
                validator = request.env["auth.jwt.validator"].sudo()._get_validator_by_name(None)
                if not validator:
                    return False

                payload = validator._decode(access_token)
                uid = validator._get_and_check_uid(payload)

                if uid:
                    user = request.env["res.users"].sudo().browse(uid)
                    return user.has_group(self.VERBOSE_API_ERROR_GROUP)

            return False
        except Exception:
            return False
