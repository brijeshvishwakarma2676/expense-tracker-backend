from datetime import date
from decimal import Decimal

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.budget import Budget
from app.repositories.base import BaseRepository


class BudgetRepository(BaseRepository[Budget]):
    def __init__(self, db: AsyncSession) -> None:
        super().__init__(db, Budget)

    async def get_by_category_month(self, user_id: int, category_id: int, month: date) -> Budget | None:
        stmt = select(Budget).where(
            Budget.user_id == user_id, Budget.category_id == category_id, Budget.month == month
        )
        return (await self.db.execute(stmt)).scalar_one_or_none()

    async def map_for_month(self, user_id: int, month: date) -> dict[int, Budget]:
        stmt = select(Budget).where(Budget.user_id == user_id, Budget.month == month)
        rows = (await self.db.execute(stmt)).scalars().all()
        return {row.category_id: row for row in rows}

    async def upsert(self, *, user_id: int, category_id: int, month: date, amount: Decimal) -> Budget:
        existing = await self.get_by_category_month(user_id, category_id, month)
        if existing is not None:
            existing.amount = amount
            await self.db.flush()
            return existing
        budget = Budget(user_id=user_id, category_id=category_id, month=month, amount=amount)
        self.db.add(budget)
        await self.db.flush()
        return budget

    async def delete_by_category_month(self, user_id: int, category_id: int, month: date) -> bool:
        budget = await self.get_by_category_month(user_id, category_id, month)
        if budget is None:
            return False
        await self.db.execute(
            delete(Budget).where(
                Budget.user_id == user_id, Budget.category_id == category_id, Budget.month == month
            )
        )
        return True
