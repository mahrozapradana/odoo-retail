from datetime import datetime, timezone
from typing import TypeVar, Generic, Union, Any, Optional
from pydantic import BaseModel, Field, ConfigDict, model_validator, field_serializer
from odoo.models import BaseModel as OdooBaseModel

T = TypeVar("T", bound=BaseModel)

def generic_odoo_getter(model_cls: Any, odoo_obj: OdooBaseModel) -> dict:
    """Convert Odoo record to dict matching Pydantic model fields"""
    result = {}

    for field_name, pydantic_field in model_cls.model_fields.items():
        key = pydantic_field.alias or field_name
        if field_name not in odoo_obj._fields:
            result[key] = None
            continue

        odoo_field = odoo_obj._fields[field_name]
        value = getattr(odoo_obj, field_name, None)

        # Handle special cases
        if odoo_field.type == "boolean":
            # Boolean False is valid, preserve it
            value = bool(value)

        elif odoo_field.type == "many2one":
            if not value:
                value = None
            elif 'str' in str(pydantic_field.annotation):
                # Pydantic expects UUID string
                value = value.api_id
            # else: leave as recordset for OdooRelatedRecord

        elif odoo_field.type in ["one2many", "many2many"]:
            if not value:
                value = []
            else:
                # Check what Pydantic expects
                annotation_str = str(pydantic_field.annotation)

                if 'str' in annotation_str:
                    # Expects list[str] - convert to UUIDs
                    value = [rec.api_id for rec in value]
                else:
                    # Expects list[SomeSchema] - convert to list and let Pydantic handle
                    value = list(value)

        else:
            # All other types: Convert Odoo's False to None
            # (char, text, html, integer, float, date, datetime, selection, etc.)
            value = value if value is not False else None

        result[key] = value
    return result


class OdooRecord(BaseModel):
    """Base schema for Odoo records with common fields"""
    api_id: str = Field(alias="id")
    create_date: Optional[datetime] = Field(default=None, alias="created_at")
    write_date: Optional[datetime] = Field(default=None, alias="updated_at")

    model_config = ConfigDict(
        from_attributes=True,
        validate_by_name=True,   # Accept field name (api_id, create_date)
        validate_by_alias=True,  # Accept alias (id, created_at)
    )

    @model_validator(mode="before")
    @classmethod
    def transform_odoo(cls, data: Any) -> Any:
        if isinstance(data, OdooBaseModel):
            return generic_odoo_getter(cls, data)
        return data

    @field_serializer('create_date', 'write_date')
    def serialize_datetime(self, dt: Optional[datetime]) -> Optional[str]:
        if dt is None:
            return None
        # Remove microseconds
        dt = dt.replace(microsecond=0)
        # Ensure UTC
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.isoformat()


class OdooRelatedRecord(BaseModel):
    """Schema for nested many2one fields"""
    id: str
    display_name: str

    model_config = ConfigDict(from_attributes=True)

    @model_validator(mode="before")
    @classmethod
    def transform_odoo(cls, data: Any) -> Optional[dict]:
        if isinstance(data, OdooBaseModel):
            if not data:
                return None
            return {
                'id': data.api_id,  # pyright: ignore[reportAttributeAccessIssue]
                'display_name': data.display_name
            }
        return data


class BaseResponse(BaseModel):
    success: bool = True
    message: str = "OK"
    response_ts: int = Field(default_factory=lambda: int(datetime.now(timezone.utc).timestamp()))


class Record(BaseResponse, Generic[T]):
    result: T


class Recordset(BaseResponse, Generic[T]):
    result: list[T]


class GenericResponse(BaseResponse):
    """
    Generic response for ad-hoc data.

    Use this for quick prototyping or simple endpoints.
    For production, create proper typed schemas.

    Example:
        return GenericResponse(result={'name': user.name})
    """
    result: dict[str, Any] = Field(default_factory=dict)


class PaginationInfo(BaseModel):
    page: int
    per_page: int
    count: int
    total_count: int


class PagedRecordset(Recordset, Generic[T]):
    result_info: PaginationInfo


class Paging(BaseModel):
    limit: int
    offset: int


class ValidationErrorMessages(BaseResponse):
    success: bool = False
    message: str = "Validation Error"
    result: dict[str, str] = Field(examples=[{
        "field_name_1": "Field is required",
        "field_name_2": "Value must be a valid email address",
    }])
