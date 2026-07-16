from fastapi import APIRouter, Request, status

from app.api.deps import CurrentUserIdDep, DatabaseDep, limiter
from app.schemas.auth import (
    ChangePasswordRequest,
    LoginRequest,
    LogoutRequest,
    RefreshRequest,
    RegisterRequest,
    TokenOut,
    TokenPairOut,
)
from app.schemas.user import UserOut, UserUpdate
from app.services import auth_service

router = APIRouter()


@router.post("/register", response_model=TokenPairOut, status_code=status.HTTP_201_CREATED)
@limiter.limit("5/minute")
async def register(request: Request, body: RegisterRequest, db: DatabaseDep):
    return await auth_service.register_user(db, body)


@router.post("/login", response_model=TokenPairOut)
@limiter.limit("10/minute")
async def login(request: Request, body: LoginRequest, db: DatabaseDep):
    return await auth_service.authenticate_user(db, body)


@router.post("/refresh", response_model=TokenOut)
@limiter.limit("20/minute")
async def refresh(request: Request, body: RefreshRequest, db: DatabaseDep):
    return await auth_service.refresh_tokens(db, body.refresh_token)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(body: LogoutRequest, db: DatabaseDep):
    await auth_service.logout(db, body.refresh_token)


@router.post("/logout-all", status_code=status.HTTP_204_NO_CONTENT)
async def logout_all(user_id: CurrentUserIdDep, db: DatabaseDep):
    await auth_service.logout_all(db, user_id)


@router.get("/me", response_model=UserOut)
async def me(user_id: CurrentUserIdDep, db: DatabaseDep):
    return await auth_service.get_me(db, user_id)


@router.patch("/me", response_model=UserOut)
async def update_me(body: UserUpdate, user_id: CurrentUserIdDep, db: DatabaseDep):
    return await auth_service.update_me(db, user_id, body)


@router.post("/change-password", status_code=status.HTTP_204_NO_CONTENT)
async def change_password(body: ChangePasswordRequest, user_id: CurrentUserIdDep, db: DatabaseDep):
    await auth_service.change_password(db, user_id, body)
