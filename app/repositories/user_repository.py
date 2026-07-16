from datetime import datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.user import User
from app.repositories.base import BaseRepository


class UserRepository(BaseRepository[User]):
    def __init__(self, db: AsyncSession) -> None:
        super().__init__(db, User)

    async def get_by_id(self, user_id: int) -> User | None:
        return (await self.db.execute(select(User).where(User.id == user_id))).scalar_one_or_none()

    async def get_by_email(self, email: str) -> User | None:
        return (await self.db.execute(select(User).where(User.email == email))).scalar_one_or_none()

    async def create(self, *, email: str, password_hash: str, full_name: str, currency_code: str) -> User:
        user = User(email=email, password_hash=password_hash, full_name=full_name, currency_code=currency_code)
        self.db.add(user)
        await self.db.flush()
        # created_at/updated_at are server-generated (D-20) — unknown to the ORM until refreshed.
        await self.db.refresh(user)
        return user

    async def record_failed_login(self, user: User) -> None:
        user.failed_login_count += 1
        await self.db.flush()

    async def lock_account(self, user: User, until: datetime) -> None:
        user.locked_until = until
        user.failed_login_count = 0
        await self.db.flush()

    async def reset_lockout(self, user: User) -> None:
        user.failed_login_count = 0
        user.locked_until = None
        await self.db.flush()

    async def update_profile(self, user: User, **fields) -> User:
        for key, value in fields.items():
            setattr(user, key, value)
        await self.db.flush()
        return user

    async def update_password_hash(self, user: User, password_hash: str) -> None:
        user.password_hash = password_hash
        await self.db.flush()
