from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, field_validator

from app.core.config import PAYMENT_METHODS
from app.schemas.category import CategoryEmbedOut
from app.schemas.common import MoneyOut, UtcDatetimeOut

MAX_AMOUNT = Decimal("99999999.99")


def _validate_amount(v: Decimal) -> Decimal:
    if v <= 0:
        raise ValueError("Enter an amount above 0")
    if v > MAX_AMOUNT:
        raise ValueError("Amount is too large")
    if v.as_tuple().exponent < -2:
        raise ValueError("Use at most 2 decimal places")
    return v


def _validate_expense_date(v: date) -> date:
    if v > date.today():
        raise ValueError("Date can't be in the future")
    return v


def _validate_note(v: str | None) -> str | None:
    if v is None:
        return v
    v = v.strip()
    if not v:
        return None
    if len(v) > 255:
        raise ValueError("Note is too long (max 255 characters)")
    return v


def _validate_payment_method(v: str | None) -> str | None:
    if v is not None and v not in PAYMENT_METHODS:
        raise ValueError("Choose a valid payment method")
    return v


class ExpenseCreate(BaseModel):
    category_id: int
    amount: Decimal
    expense_date: date
    note: str | None = None
    payment_method: str = "other"

    _v_amount = field_validator("amount")(_validate_amount)
    _v_date = field_validator("expense_date")(_validate_expense_date)
    _v_note = field_validator("note")(_validate_note)
    _v_payment_method = field_validator("payment_method")(_validate_payment_method)


class ExpenseUpdate(BaseModel):
    category_id: int | None = None
    amount: Decimal | None = None
    expense_date: date | None = None
    note: str | None = None
    payment_method: str | None = None

    @field_validator("amount")
    @classmethod
    def _check_amount(cls, v: Decimal | None) -> Decimal | None:
        return _validate_amount(v) if v is not None else v

    @field_validator("expense_date")
    @classmethod
    def _check_date(cls, v: date | None) -> date | None:
        return _validate_expense_date(v) if v is not None else v

    @field_validator("note")
    @classmethod
    def _check_note(cls, v: str | None) -> str | None:
        return _validate_note(v)

    @field_validator("payment_method")
    @classmethod
    def _check_payment_method(cls, v: str | None) -> str | None:
        return _validate_payment_method(v)


class ExpenseOut(BaseModel):
    id: int
    amount: MoneyOut
    expense_date: date
    note: str | None
    payment_method: str
    category: CategoryEmbedOut
    created_at: UtcDatetimeOut
    updated_at: UtcDatetimeOut

    model_config = ConfigDict(from_attributes=True)


@dataclass
class ExpenseListFilters:
    """Plain value container built by the router after validating query params (see
    api/v1/expenses.py) — cross-field checks there raise FieldValidationError directly,
    which sidesteps FastAPI's uncertain error-location mapping for Depends()-bundled
    pydantic models on cross-field (model-level) validators."""

    page: int = 1
    page_size: int = 20
    category_id: int | None = None
    start_date: date | None = None
    end_date: date | None = None
    q: str | None = None
    payment_method: str | None = None
    min_amount: Decimal | None = None
    max_amount: Decimal | None = None
    sort_by: Literal["expense_date", "amount", "created_at"] = "expense_date"
    sort_dir: Literal["asc", "desc"] = "desc"
