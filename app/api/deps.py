from typing import Annotated

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from slowapi import Limiter
from slowapi.util import get_remote_address
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import security
from app.core.exceptions import AppError, AuthMissingTokenError
from app.db.session import SessionLocal

limiter = Limiter(key_func=get_remote_address)

bearer_scheme = HTTPBearer(auto_error=False)


async def get_db() -> AsyncSession:
    async with SessionLocal() as session:
        try:
            yield session
        except AppError:
            # AppError is an expected domain outcome (e.g. InvalidCredentialsError after an
            # intentional failed_login_count increment) — its side effects must still commit.
            await session.commit()
            raise
        except Exception:
            await session.rollback()
            raise
        else:
            await session.commit()


DatabaseDep = Annotated[AsyncSession, Depends(get_db)]


async def get_current_user_id(
    request: Request,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)],
) -> int:
    if credentials is None or not credentials.credentials:
        raise AuthMissingTokenError()
    payload = security.decode_token(credentials.credentials, "access")
    user_id = int(payload["sub"])
    request.state.user_id = user_id
    return user_id


CurrentUserIdDep = Annotated[int, Depends(get_current_user_id)]
