
from fastapi import APIRouter

from ..schemas.base import ValidationErrorMessages

router = APIRouter(responses={422: {"model": ValidationErrorMessages}})
