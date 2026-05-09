from starlette import status
from starlette.exceptions import HTTPException

from odoo.addons.fastapi.error_handlers import convert_exception_to_status_body
from odoo.exceptions import (
    ValidationError as OdooValidationError,
    UserError,
    AccessError,
    AccessDenied,
    MissingError
)

from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.utils import is_body_allowed_for_status_code
from pydantic import ValidationError


def format_validation_errors(errors):
    """Format Pydantic validation errors for user-friendly display"""
    formatted_errors = {}

    for error in errors:
        loc = ".".join(map(str, error["loc"]))
        msg = error["msg"]

        # Make error messages more user-friendly
        if error["type"] == "value_error":
            formatted_errors[loc] = msg
        elif error["type"] == "missing":
            formatted_errors[loc] = "This field is required"
        elif error["type"] == "date_parsing":
            formatted_errors[loc] = "Please provide a valid date in YYYY-MM-DD format"
        elif error["type"] == "literal_error":
            expected_values = error.get('ctx', {}).get('expected', [])
            if expected_values:
                formatted_errors[loc] = f"Invalid value. Allowed values: {', '.join(expected_values)}"
            else:
                formatted_errors[loc] = "Invalid value provided"
        elif error["type"] == "string_type":
            formatted_errors[loc] = "This field must be text"
        elif error["type"] == "int_type":
            formatted_errors[loc] = "This field must be a number"
        else:
            cleaned_msg = msg.replace("Value error, ", "").replace("Input should be ", "")
            formatted_errors[loc] = cleaned_msg

    return formatted_errors


def custom_convert_exception_to_status_body(
    exc: Exception,
    verbose: bool = False
) -> tuple[int, dict]:
    """
    Convert exception to HTTP status code and response body.

    Error visibility rules:
    - Validation errors (4xx): Always show (they're about user input)
    - Server errors (5xx): Only show if verbose=True
    """
    body: dict = {"success": False}

    # ============================================
    # CLIENT ERRORS (4xx) - ALWAYS SHOW DETAILS
    # These are user mistakes, safe to expose
    # ============================================

    if isinstance(exc, RequestValidationError):
        # Pydantic validation - user input error
        status_code = status.HTTP_422_UNPROCESSABLE_ENTITY
        if is_body_allowed_for_status_code(status_code):
            body.update({
                "message": "Validation Error",
                "result": jsonable_encoder(format_validation_errors(exc.errors()))
            })
        return status_code, body

    elif isinstance(exc, ValidationError):
        # Pydantic validation - user input error
        status_code = status.HTTP_422_UNPROCESSABLE_ENTITY
        if is_body_allowed_for_status_code(status_code):
            body.update({
                "message": "Validation Error",
                "result": jsonable_encoder(format_validation_errors(exc.errors()))
            })
        return status_code, body

    elif isinstance(exc, HTTPException):
        # FastAPI HTTP exceptions - usually safe
        status_code = exc.status_code
        if is_body_allowed_for_status_code(status_code):
            body["message"] = exc.detail
        return status_code, body

    elif isinstance(exc, MissingError):
        # Record not found - safe to show
        status_code = status.HTTP_404_NOT_FOUND
        if is_body_allowed_for_status_code(status_code):
            body.update({
                "message": "Not Found",
                "result": {"error": "The requested resource does not exist"}
            })
        return status_code, body

    # ============================================
    # CONDITIONAL ERRORS - DEPENDS ON CONTEXT
    # ============================================

    elif isinstance(exc, OdooValidationError):
        # Odoo validation - could be user error OR business logic
        status_code = status.HTTP_422_UNPROCESSABLE_ENTITY
        if is_body_allowed_for_status_code(status_code):
            # Show error message (usually safe - about user data)
            body.update({
                "message": "Validation Error",
                "result": {"error": str(exc)}
            })
        return status_code, body

    elif isinstance(exc, UserError):
        # Odoo user error - usually safe to show
        status_code = status.HTTP_400_BAD_REQUEST
        if is_body_allowed_for_status_code(status_code):
            body.update({
                "message": "Bad Request",
                "result": {"error": str(exc)}
            })
        return status_code, body

    elif isinstance(exc, (AccessError, AccessDenied)):
        # Access control - don't leak details about what exists
        status_code = status.HTTP_403_FORBIDDEN
        if is_body_allowed_for_status_code(status_code):
            body.update({
                "message": "Forbidden",
                "result": {"error": "Access denied"}
            })
        return status_code, body

    # ============================================
    # SERVER ERRORS (5xx) - HIDE UNLESS VERBOSE
    # These might expose sensitive info
    # ============================================

    # For all other exceptions
    status_code, base_body = convert_exception_to_status_body(exc)

    if status_code >= 500:
        # Server error - potentially sensitive
        if is_body_allowed_for_status_code(status_code):
            if verbose:
                # Show details to authorized users
                actual_error = str(exc) if str(exc) else "Internal Server Error"
                body.update({
                    "message": "Internal Server Error",
                    "result": {"error": actual_error}
                })
            else:
                # Generic message for everyone else
                body.update({
                    "message": "Internal Server Error",
                    "result": {
                        "error": "An unexpected error occurred. Please try again later."
                    }
                })
        return status_code, body

    # Other status codes - use base handler
    if isinstance(base_body, dict):
        base_body["success"] = False
    return status_code, base_body
