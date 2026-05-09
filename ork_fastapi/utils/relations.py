from typing import Dict, Any, Optional
from fastapi import HTTPException
from odoo.api import Environment


def resolve_uuid_to_id(
    env: Environment,
    model: str,
    uuid: Optional[str],
    field_name: str = "id"
) -> Optional[int]:
    """
    Convert UUID to database ID for relational fields.

    Args:
        env: Odoo environment
        model: Model name (e.g., 'res.partner')
        uuid: UUID string from request
        field_name: Field name for error message

    Returns:
        Database ID or None

    Raises:
        HTTPException: If UUID not found
    """
    if not uuid:
        return None
    company_ids = env.user.company_ids.ids
    record = env[model].with_context(allowed_company_ids=company_ids).search([('api_id', '=', uuid)], limit=1)
    if not record:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid {field_name}: {model} with ID '{uuid}' not found"
        )

    return record.id


def resolve_relations(
    env: Environment,
    vals: Dict[str, Any],
    field_models: Dict[str, str]
) -> Dict[str, Any]:
    """
    Convert all UUID fields to database IDs in vals dict.

    Args:
        env: Odoo environment
        vals: Dictionary with UUID values
        field_models: Custom field→model mapping

    Returns:
        vals dict with UUIDs converted to IDs
    """
    for field, model in field_models.items():
        if field in vals and vals[field]:
            vals[field] = resolve_uuid_to_id(env, model, vals[field], field)

    return vals
