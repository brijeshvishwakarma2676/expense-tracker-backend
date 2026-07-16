import uuid
from datetime import datetime, timedelta, timezone
from typing import Literal

import bcrypt
import jwt

from app.core.config import settings
from app.core.exceptions import AuthInvalidTokenError, AuthTokenExpiredError


def hash_password(password: str) -> str:
    salt = bcrypt.gensalt(rounds=settings.bcrypt_rounds)
    return bcrypt.hashpw(password.encode("utf-8"), salt).decode("utf-8")


def verify_password(plain_password: str, hashed_password: str) -> bool:
    return bcrypt.checkpw(plain_password.encode("utf-8"), hashed_password.encode("utf-8"))


def create_access_token(user_id: int) -> str:
    # PyJWT converts datetime claims via .timestamp(), which mis-reads naive datetimes
    # as local time — so JWT claims use tz-aware UTC, distinct from the naive utc_now()
    # used for DB columns (MySQL DATETIME carries no tz info).
    now = datetime.now(timezone.utc)
    payload = {
        "sub": str(user_id),
        "type": "access",
        "jti": str(uuid.uuid4()),
        "iat": now,
        "exp": now + timedelta(minutes=settings.jwt_access_ttl_min),
    }
    return jwt.encode(payload, settings.jwt_secret_key, algorithm="HS256")


def create_refresh_token(user_id: int) -> tuple[str, str, datetime]:
    """Returns (jwt, jti, expires_at) — expires_at is naive UTC, for storing in refresh_tokens.expires_at."""
    now_aware = datetime.now(timezone.utc)
    jti = str(uuid.uuid4())
    expires_at_aware = now_aware + timedelta(days=settings.jwt_refresh_ttl_days)
    payload = {"sub": str(user_id), "type": "refresh", "jti": jti, "iat": now_aware, "exp": expires_at_aware}
    token = jwt.encode(payload, settings.jwt_secret_key, algorithm="HS256")
    return token, jti, expires_at_aware.replace(tzinfo=None)


def decode_token(token: str, expected_type: Literal["access", "refresh"]) -> dict:
    try:
        payload = jwt.decode(token, settings.jwt_secret_key, algorithms=["HS256"])
    except jwt.ExpiredSignatureError:
        raise AuthTokenExpiredError()
    except jwt.PyJWTError:
        raise AuthInvalidTokenError()
    if payload.get("type") != expected_type:
        raise AuthInvalidTokenError()
    return payload
