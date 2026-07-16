from datetime import date
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.time import current_month_str, format_month, month_bounds, parse_month, shift_month, utc_now
from app.repositories.budget_repository import BudgetRepository
from app.repositories.category_repository import CategoryRepository
from app.repositories.expense_repository import ExpenseRepository

ZERO = Decimal("0.00")


def _round_money(value: Decimal) -> Decimal:
    return value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def _round_percent(value: Decimal) -> float:
    return float(value.quantize(Decimal("0.1"), rounding=ROUND_HALF_UP))


async def get_summary(db: AsyncSession, user_id: int, month: str) -> dict:
    month_date = parse_month(month)
    start, end = month_bounds(month_date)

    expenses = ExpenseRepository(db)
    total_spent = _round_money(await expenses.sum_active_in_range(user_id, start, end))
    expense_count = await expenses.count_active_in_range(user_id, start, end)

    today = utc_now().date()
    days = (today - start).days + 1 if month == current_month_str() else (end - start).days + 1
    daily_average = _round_money(total_spent / days) if days > 0 else ZERO

    stats_by_category = await expenses.stats_by_category_in_range(user_id, start, end)
    top_category = None
    if stats_by_category:
        top_category_id = max(stats_by_category, key=lambda cid: stats_by_category[cid][0])
        category = await CategoryRepository(db).get_by_id_for_user(top_category_id, user_id)
        if category is not None:
            top_category = {
                "category_id": category.id,
                "name": category.name,
                "color": category.color,
                "total": _round_money(stats_by_category[top_category_id][0]),
            }

    budgets_by_category = await BudgetRepository(db).map_for_month(user_id, month_date)
    budget = None
    if budgets_by_category:
        total_budget = _round_money(sum((b.amount for b in budgets_by_category.values()), ZERO))
        percent_used = _round_percent(total_spent / total_budget * 100) if total_budget > 0 else 0.0
        budget = {"total_budget": total_budget, "total_spent": total_spent, "percent_used": percent_used}

    return {
        "month": month,
        "total_spent": total_spent,
        "expense_count": expense_count,
        "daily_average": daily_average,
        "top_category": top_category,
        "budget": budget,
    }


async def get_by_category(db: AsyncSession, user_id: int, start_date: date, end_date: date) -> dict:
    stats = await ExpenseRepository(db).stats_by_category_in_range(user_id, start_date, end_date)
    grand_total = sum((s[0] for s in stats.values()), ZERO)

    items = []
    if stats:
        categories = {c.id: c for c in await CategoryRepository(db).list_active_for_user(user_id)}
        for category_id, (total, count) in stats.items():
            category = categories.get(category_id)
            if category is None:
                continue
            percent = _round_percent(total / grand_total * 100) if grand_total > 0 else 0.0
            items.append(
                {
                    "category_id": category.id,
                    "name": category.name,
                    "color": category.color,
                    "total": _round_money(total),
                    "expense_count": count,
                    "percent": percent,
                }
            )
        items.sort(key=lambda i: i["total"], reverse=True)

    return {
        "start_date": start_date.isoformat(),
        "end_date": end_date.isoformat(),
        "total": _round_money(grand_total),
        "items": items,
    }


async def get_trend(db: AsyncSession, user_id: int, months: int) -> dict:
    expenses = ExpenseRepository(db)
    current_month_date = parse_month(current_month_str())

    items = []
    for offset in range(months - 1, -1, -1):
        month_date = shift_month(current_month_date, -offset)
        start, end = month_bounds(month_date)
        total = _round_money(await expenses.sum_active_in_range(user_id, start, end))
        items.append({"month": format_month(month_date), "total": total})

    return {"items": items}


async def get_compare(db: AsyncSession, user_id: int, month: str) -> dict:
    month_date = parse_month(month)
    previous_month_date = shift_month(month_date, -1)

    expenses = ExpenseRepository(db)
    current_start, current_end = month_bounds(month_date)
    previous_start, previous_end = month_bounds(previous_month_date)

    current_totals = await expenses.sum_active_by_category_in_range(user_id, current_start, current_end)
    previous_totals = await expenses.sum_active_by_category_in_range(user_id, previous_start, previous_end)

    categories = {c.id: c for c in await CategoryRepository(db).list_active_for_user(user_id)}
    category_ids = set(current_totals) | set(previous_totals)

    ratio = settings.spike_ratio_decimal
    min_delta = settings.spike_min_delta_decimal

    items = []
    for category_id in category_ids:
        category = categories.get(category_id)
        if category is None:
            continue
        current_total = current_totals.get(category_id, ZERO)
        previous_total = previous_totals.get(category_id, ZERO)
        change_amount = current_total - previous_total
        change_percent = _round_percent(change_amount / previous_total * 100) if previous_total > 0 else None
        flagged = previous_total > 0 and current_total >= previous_total * ratio and change_amount >= min_delta
        items.append(
            {
                "category_id": category.id,
                "name": category.name,
                "color": category.color,
                "current_total": _round_money(current_total),
                "previous_total": _round_money(previous_total),
                "change_amount": _round_money(change_amount),
                "change_percent": change_percent,
                "flagged": flagged,
            }
        )

    items.sort(key=lambda i: (not i["flagged"], -i["current_total"]))

    return {
        "month": month,
        "previous_month": format_month(previous_month_date),
        "flag_rule": {"ratio": float(ratio), "min_delta": min_delta},
        "items": items,
    }
