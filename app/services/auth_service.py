import logging
from datetime import timedelta

from sqlalchemy.ext.asyncio import AsyncSession

from app.core import security
from app.core.config import DEFAULT_CATEGORIES
from app.core.exceptions import (
    AccountLockedError,
    AuthRefreshInvalidError,
    AuthRefreshReusedError,
    CurrentPasswordIncorrectError,
    EmailTakenError,
    InvalidCredentialsError,
)
from app.core.exceptions import AppError
from app.core.time import utc_now
from app.models.user import User
from app.repositories.category_repository import CategoryRepository
from app.repositories.refresh_token_repository import RefreshTokenRepository
from app.repositories.user_repository import UserRepository
from app.schemas.auth import ChangePasswordRequest, LoginRequest, RegisterRequest, TokenOut, TokenPairOut
from app.schemas.user import UserUpdate

logger = logging.getLogger("app.auth")

LOCKOUT_THRESHOLD = 5
LOCKOUT_MINUTES = 15


async def _issue_token_pair(db: AsyncSession, user: User) -> TokenOut:
    access_token = security.create_access_token(user.id)
    refresh_token, jti, expires_at = security.create_refresh_token(user.id)
    await RefreshTokenRepository(db).create(user_id=user.id, jti=jti, expires_at=expires_at)
    return TokenOut(access_token=access_token, refresh_token=refresh_token)


async def register_user(db: AsyncSession, request: RegisterRequest) -> TokenPairOut:
    users = UserRepository(db)
    if await users.get_by_email(request.email) is not None:
        raise EmailTakenError()

    user = await users.create(
        email=request.email,
        password_hash=security.hash_password(request.password),
        full_name=request.full_name,
        currency_code="INR",
    )

    categories = CategoryRepository(db)
    for name, color, icon in DEFAULT_CATEGORIES:
        await categories.create(user_id=user.id, name=name, color=color, icon=icon, is_default=True)

    tokens = await _issue_token_pair(db, user)
    logger.info("auth.registered", extra={"user_id": user.id})
    return TokenPairOut(**tokens.model_dump(), user=user)


async def authenticate_user(db: AsyncSession, request: LoginRequest) -> TokenPairOut:
    users = UserRepository(db)
    user = await users.get_by_email(request.email)
    if user is None:
        raise InvalidCredentialsError()

    now = utc_now()
    if user.locked_until is not None and user.locked_until > now:
        retry_after_seconds = int((user.locked_until - now).total_seconds())
        logger.warning("auth.locked_login_attempt", extra={"user_id": user.id})
        raise AccountLockedError(retry_after_seconds)

    if not security.verify_password(request.password, user.password_hash):
        await users.record_failed_login(user)
        if user.failed_login_count >= LOCKOUT_THRESHOLD:
            await users.lock_account(user, now + timedelta(minutes=LOCKOUT_MINUTES))
            logger.warning("auth.account_locked", extra={"user_id": user.id})
        raise InvalidCredentialsError()

    await users.reset_lockout(user)
    tokens = await _issue_token_pair(db, user)
    logger.info("auth.login_success", extra={"user_id": user.id})
    return TokenPairOut(**tokens.model_dump(), user=user)


async def refresh_tokens(db: AsyncSession, refresh_token: str) -> TokenOut:
    try:
        payload = security.decode_token(refresh_token, "refresh")
    except AppError:
        raise AuthRefreshInvalidError()

    user_id = int(payload["sub"])
    jti = payload["jti"]

    tokens_repo = RefreshTokenRepository(db)
    row = await tokens_repo.get_by_jti(jti)
    if row is None:
        raise AuthRefreshInvalidError()

    if row.revoked_at is not None:
        await tokens_repo.revoke_all_for_user(user_id)
        logger.warning("auth.refresh_reuse_detected", extra={"user_id": user_id})
        raise AuthRefreshReusedError()

    if row.expires_at <= utc_now():
        raise AuthRefreshInvalidError()

    await tokens_repo.revoke(row)

    access_token = security.create_access_token(user_id)
    new_refresh_token, new_jti, new_expires_at = security.create_refresh_token(user_id)
    await tokens_repo.create(user_id=user_id, jti=new_jti, expires_at=new_expires_at)
    return TokenOut(access_token=access_token, refresh_token=new_refresh_token)


async def logout(db: AsyncSession, refresh_token: str) -> None:
    try:
        payload = security.decode_token(refresh_token, "refresh")
    except AppError:
        return
    row = await RefreshTokenRepository(db).get_by_jti(payload["jti"])
    if row is not None and row.revoked_at is None:
        await RefreshTokenRepository(db).revoke(row)


async def logout_all(db: AsyncSession, user_id: int) -> None:
    await RefreshTokenRepository(db).revoke_all_for_user(user_id)
    logger.info("auth.logout_all", extra={"user_id": user_id})


async def get_me(db: AsyncSession, user_id: int) -> User:
    return await UserRepository(db).get_by_id(user_id)


async def update_me(db: AsyncSession, user_id: int, patch: UserUpdate) -> User:
    users = UserRepository(db)
    user = await users.get_by_id(user_id)
    fields = patch.model_dump(exclude_unset=True, exclude_none=True)
    if fields:
        await users.update_profile(user, **fields)
    return user


async def change_password(db: AsyncSession, user_id: int, request: ChangePasswordRequest) -> None:
    users = UserRepository(db)
    user = await users.get_by_id(user_id)
    if not security.verify_password(request.current_password, user.password_hash):
        raise CurrentPasswordIncorrectError()
    await users.update_password_hash(user, security.hash_password(request.new_password))
    await RefreshTokenRepository(db).revoke_all_for_user(user_id)
    logger.info("auth.password_changed", extra={"user_id": user_id})
