from datetime import date
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.expense import Expense
from app.repositories.base import BaseRepository


class ExpenseRepository(BaseRepository[Expense]):
    def __init__(self, db: AsyncSession) -> None:
        super().__init__(db, Expense)

    async def get_active_by_id(self, expense_id: int, user_id: int) -> Expense | None:
        stmt = (
            select(Expense)
            .options(selectinload(Expense.category))
            .where(Expense.id == expense_id, Expense.user_id == user_id, Expense.deleted_at.is_(None))
        )
        return (await self.db.execute(stmt)).scalar_one_or_none()

    async def list_for_user(self, user_id: int, filters) -> tuple[list[Expense], int]:
        stmt = (
            select(Expense)
            .options(selectinload(Expense.category))
            .where(Expense.user_id == user_id, Expense.deleted_at.is_(None))
        )
        if filters.category_id is not None:
            stmt = stmt.where(Expense.category_id == filters.category_id)
        if filters.start_date is not None:
            stmt = stmt.where(Expense.expense_date >= filters.start_date)
        if filters.end_date is not None:
            stmt = stmt.where(Expense.expense_date <= filters.end_date)
        if filters.q:
            escaped = filters.q.replace("\\", "\\\\").replace("%", r"\%").replace("_", r"\_")
            stmt = stmt.where(Expense.note.ilike(f"%{escaped}%"))
        if filters.payment_method is not None:
            stmt = stmt.where(Expense.payment_method == filters.payment_method)
        if filters.min_amount is not None:
            stmt = stmt.where(Expense.amount >= filters.min_amount)
        if filters.max_amount is not None:
            stmt = stmt.where(Expense.amount <= filters.max_amount)

        sort_columns = {
            "expense_date": Expense.expense_date,
            "amount": Expense.amount,
            "created_at": Expense.created_at,
        }
        sort_col = sort_columns[filters.sort_by]
        order = sort_col.desc() if filters.sort_dir == "desc" else sort_col.asc()
        stmt = stmt.order_by(order, Expense.id.desc())

        return await self.paginate(stmt, filters.page, filters.page_size)

    async def create(self, expense: Expense) -> Expense:
        self.db.add(expense)
        await self.db.flush()
        # category is a relationship (needs eager reload); created_at/updated_at are
        # server-generated (D-20) and unknown to the ORM until refreshed.
        await self.db.refresh(expense, attribute_names=["category", "created_at", "updated_at"])
        return expense

    async def sum_active_in_range(self, user_id: int, start: date, end: date) -> Decimal:
        stmt = select(func.coalesce(func.sum(Expense.amount), 0)).where(
            Expense.user_id == user_id,
            Expense.deleted_at.is_(None),
            Expense.expense_date >= start,
            Expense.expense_date <= end,
        )
        return Decimal((await self.db.execute(stmt)).scalar_one())

    async def count_active_in_range(self, user_id: int, start: date, end: date) -> int:
        stmt = select(func.count()).select_from(Expense).where(
            Expense.user_id == user_id,
            Expense.deleted_at.is_(None),
            Expense.expense_date >= start,
            Expense.expense_date <= end,
        )
        return (await self.db.execute(stmt)).scalar_one()

    async def sum_active_by_category_in_range(self, user_id: int, start: date, end: date) -> dict[int, Decimal]:
        stmt = (
            select(Expense.category_id, func.sum(Expense.amount))
            .where(
                Expense.user_id == user_id,
                Expense.deleted_at.is_(None),
                Expense.expense_date >= start,
                Expense.expense_date <= end,
            )
            .group_by(Expense.category_id)
        )
        rows = (await self.db.execute(stmt)).all()
        return {row[0]: Decimal(row[1]) for row in rows}

    async def stats_by_category_in_range(self, user_id: int, start: date, end: date) -> dict[int, tuple[Decimal, int]]:
        stmt = (
            select(Expense.category_id, func.sum(Expense.amount), func.count())
            .where(
                Expense.user_id == user_id,
                Expense.deleted_at.is_(None),
                Expense.expense_date >= start,
                Expense.expense_date <= end,
            )
            .group_by(Expense.category_id)
        )
        rows = (await self.db.execute(stmt)).all()
        return {row[0]: (Decimal(row[1]), row[2]) for row in rows}
