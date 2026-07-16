from typing import Generic, TypeVar

from sqlalchemy import Select, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.time import utc_now

ModelT = TypeVar("ModelT")


class BaseRepository(Generic[ModelT]):
    def __init__(self, db: AsyncSession, model: type[ModelT]) -> None:
        self.db = db
        self.model = model

    async def get_by_id_for_user(self, id_: int, user_id: int) -> ModelT | None:
        stmt = select(self.model).where(self.model.id == id_, self.model.user_id == user_id)
        if hasattr(self.model, "deleted_at"):
            stmt = stmt.where(self.model.deleted_at.is_(None))
        return (await self.db.execute(stmt)).scalar_one_or_none()

    async def soft_delete(self, obj: ModelT) -> None:
        obj.deleted_at = utc_now()
        await self.db.flush()

    async def paginate(self, stmt: Select, page: int, page_size: int) -> tuple[list[ModelT], int]:
        total = (await self.db.execute(select(func.count()).select_from(stmt.subquery()))).scalar_one()
        rows = (await self.db.execute(stmt.offset((page - 1) * page_size).limit(page_size))).scalars().all()
        return list(rows), total
