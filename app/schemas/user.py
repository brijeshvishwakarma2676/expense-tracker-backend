from pydantic import BaseModel, ConfigDict, EmailStr, field_validator

from app.core.config import SUPPORTED_CURRENCIES
from app.schemas.common import UtcDatetimeOut


class UserOut(BaseModel):
    id: int
    email: EmailStr
    full_name: str
    currency_code: str
    created_at: UtcDatetimeOut

    model_config = ConfigDict(from_attributes=True)


class UserUpdate(BaseModel):
    full_name: str | None = None
    currency_code: str | None = None

    @field_validator("full_name")
    @classmethod
    def _validate_full_name(cls, v: str | None) -> str | None:
        if v is None:
            return v
        v = v.strip()
        if not (2 <= len(v) <= 100):
            raise ValueError("Name must be 2–100 characters")
        return v

    @field_validator("currency_code")
    @classmethod
    def _validate_currency(cls, v: str | None) -> str | None:
        if v is not None and v not in SUPPORTED_CURRENCIES:
            raise ValueError("Choose a supported currency")
        return v
