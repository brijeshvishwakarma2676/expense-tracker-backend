from pydantic import BaseModel

from app.schemas.common import MoneyOut


class TopCategoryOut(BaseModel):
    category_id: int
    name: str
    color: str
    total: MoneyOut


class BudgetRollupOut(BaseModel):
    total_budget: MoneyOut
    total_spent: MoneyOut
    percent_used: float


class SummaryOut(BaseModel):
    month: str
    total_spent: MoneyOut
    expense_count: int
    daily_average: MoneyOut
    top_category: TopCategoryOut | None
    budget: BudgetRollupOut | None


class ByCategoryItemOut(BaseModel):
    category_id: int
    name: str
    color: str
    total: MoneyOut
    expense_count: int
    percent: float


class ByCategoryOut(BaseModel):
    start_date: str
    end_date: str
    total: MoneyOut
    items: list[ByCategoryItemOut]


class TrendItemOut(BaseModel):
    month: str
    total: MoneyOut


class TrendOut(BaseModel):
    items: list[TrendItemOut]


class FlagRuleOut(BaseModel):
    ratio: float
    min_delta: MoneyOut


class CompareItemOut(BaseModel):
    category_id: int
    name: str
    color: str
    current_total: MoneyOut
    previous_total: MoneyOut
    change_amount: MoneyOut
    change_percent: float | None
    flagged: bool


class CompareOut(BaseModel):
    month: str
    previous_month: str
    flag_rule: FlagRuleOut
    items: list[CompareItemOut]
