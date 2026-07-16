from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, field_validator

from app.core.time import is_valid_month_str
from app.schemas.common import MoneyOut
from app.schemas.expense import MAX_AMOUNT


def _validate_budget_amount(v: Decimal) -> Decimal:
    if v <= 0:
        raise ValueError("Enter a budget above 0")
    if v > MAX_AMOUNT:
        raise ValueError("Amount is too large")
    if v.as_tuple().exponent < -2:
        raise ValueError("Use at most 2 decimal places")
    return v


class BudgetPut(BaseModel):
    month: str
    amount: Decimal

    @field_validator("month")
    @classmethod
    def _check_month(cls, v: str) -> str:
        if not is_valid_month_str(v):
            raise ValueError("Use the YYYY-MM format")
        return v

    _v_amount = field_validator("amount")(_validate_budget_amount)


class BudgetPutOut(BaseModel):
    category_id: int
    month: str
    amount: MoneyOut


class BudgetBoardItemOut(BaseModel):
    category_id: int
    name: str
    color: str
    icon: str
    budget_amount: MoneyOut | None
    spent: MoneyOut
    remaining: MoneyOut | None
    percent_used: float | None
    status: Literal["ok", "warning", "over", "none"]


class BudgetBoardOut(BaseModel):
    month: str
    items: list[BudgetBoardItemOut]
