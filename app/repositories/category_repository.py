from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.budget import Budget
from app.models.category import Category
from app.models.expense import Expense
from app.repositories.base import BaseRepository


class CategoryRepository(BaseRepository[Category]):
    def __init__(self, db: AsyncSession) -> None:
        super().__init__(db, Category)

    async def list_active_for_user(self, user_id: int) -> list[Category]:
        stmt = (
            select(Category)
            .where(Category.user_id == user_id, Category.deleted_at.is_(None))
            .order_by(Category.name.asc())
        )
        return list((await self.db.execute(stmt)).scalars().all())

    async def find_active_by_name_ci(self, user_id: int, name: str, exclude_id: int | None = None) -> Category | None:
        stmt = select(Category).where(
            Category.user_id == user_id,
            Category.deleted_at.is_(None),
            func.lower(Category.name) == name.lower(),
        )
        if exclude_id is not None:
            stmt = stmt.where(Category.id != exclude_id)
        return (await self.db.execute(stmt)).scalar_one_or_none()

    async def create(self, *, user_id: int, name: str, color: str, icon: str, is_default: bool) -> Category:
        category = Category(user_id=user_id, name=name, color=color, icon=icon, is_default=is_default)
        self.db.add(category)
        await self.db.flush()
        # created_at/updated_at are server-generated (D-20) — unknown to the ORM until refreshed.
        await self.db.refresh(category)
        return category

    async def count_active_expenses(self, category_id: int, user_id: int) -> int:
        stmt = select(func.count()).select_from(Expense).where(
            Expense.category_id == category_id,
            Expense.user_id == user_id,
            Expense.deleted_at.is_(None),
        )
        return (await self.db.execute(stmt)).scalar_one()

    async def delete_budgets_for_category(self, category_id: int, user_id: int) -> None:
        await self.db.execute(
            delete(Budget).where(Budget.category_id == category_id, Budget.user_id == user_id)
        )
