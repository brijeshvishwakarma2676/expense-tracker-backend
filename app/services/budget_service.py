from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import BudgetNotFoundError, CategoryNotFoundError
from app.core.time import month_bounds, parse_month
from app.repositories.budget_repository import BudgetRepository
from app.repositories.category_repository import CategoryRepository
from app.repositories.expense_repository import ExpenseRepository
from app.schemas.budget import BudgetPut, BudgetPutOut


def _percent_used(spent: Decimal, amount: Decimal) -> float:
    if amount == 0:
        return 0.0
    return float((spent / amount * 100).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP))


def _status_for(percent_used: float) -> str:
    if percent_used > 100:
        return "over"
    if percent_used >= 80:
        return "warning"
    return "ok"


async def get_budget_board(db: AsyncSession, user_id: int, month: str) -> dict:
    month_date = parse_month(month)
    start, end = month_bounds(month_date)

    categories = await CategoryRepository(db).list_active_for_user(user_id)
    budgets_by_category = await BudgetRepository(db).map_for_month(user_id, month_date)
    spent_by_category = await ExpenseRepository(db).sum_active_by_category_in_range(user_id, start, end)

    items = []
    for category in categories:
        spent = spent_by_category.get(category.id, Decimal("0.00")).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        budget = budgets_by_category.get(category.id)
        if budget is not None:
            percent_used = _percent_used(spent, budget.amount)
            items.append(
                {
                    "category_id": category.id,
                    "name": category.name,
                    "color": category.color,
                    "icon": category.icon,
                    "budget_amount": budget.amount,
                    "spent": spent,
                    "remaining": budget.amount - spent,
                    "percent_used": percent_used,
                    "status": _status_for(percent_used),
                }
            )
        else:
            items.append(
                {
                    "category_id": category.id,
                    "name": category.name,
                    "color": category.color,
                    "icon": category.icon,
                    "budget_amount": None,
                    "spent": spent,
                    "remaining": None,
                    "percent_used": None,
                    "status": "none",
                }
            )

    budgeted = sorted((i for i in items if i["status"] != "none"), key=lambda i: i["percent_used"], reverse=True)
    unbudgeted = sorted((i for i in items if i["status"] == "none"), key=lambda i: i["name"])
    return {"month": month, "items": budgeted + unbudgeted}


async def upsert_budget(db: AsyncSession, user_id: int, category_id: int, body: BudgetPut) -> BudgetPutOut:
    if await CategoryRepository(db).get_by_id_for_user(category_id, user_id) is None:
        raise CategoryNotFoundError()
    month_date = parse_month(body.month)
    budget = await BudgetRepository(db).upsert(user_id=user_id, category_id=category_id, month=month_date, amount=body.amount)
    return BudgetPutOut(category_id=budget.category_id, month=body.month, amount=budget.amount)


async def delete_budget(db: AsyncSession, user_id: int, category_id: int, month: str) -> None:
    month_date = parse_month(month)
    removed = await BudgetRepository(db).delete_by_category_month(user_id, category_id, month_date)
    if not removed:
        raise BudgetNotFoundError()
