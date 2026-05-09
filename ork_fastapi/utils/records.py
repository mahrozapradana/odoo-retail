from typing import Optional
from fastapi import HTTPException
from odoo.api import Environment


def get_record_by_uuid(
    env: Environment,
    model: str,
    uuid: str,
    error_msg: Optional[str] = None
):
    """
    Get Odoo record by UUID, raise 404 if not found.

    Args:
        env: Odoo environment
        model: Model name (e.g., 'res.partner')
        uuid: UUID string
        error_msg: Custom error message (optional)

    Returns:
        Odoo recordset (single record)

    Raises:
        HTTPException 404: If record not found
    """
    record = env[model].sudo().search([('api_id', '=', uuid)], limit=1)
    if not record:
        msg = error_msg or f"{model.replace('.', ' ').title()} with ID '{uuid}' not found"
        raise HTTPException(status_code=404, detail=msg)

    return record
