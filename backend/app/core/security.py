"""Password hashing and JWT access/refresh token utilities."""

from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID, uuid4

import bcrypt
import jwt
from fastapi import status

from app.core.config import Settings
from app.core.exceptions import AppError


def hash_password(password: str) -> str:
    """Hash a plaintext password using bcrypt with a random salt."""
    salt = bcrypt.gensalt(rounds=12)
    return bcrypt.hashpw(password.encode("utf-8"), salt).decode("utf-8")


def verify_password(plain_password: str, hashed_password: str | None) -> bool:
    """Verify a plaintext password against a stored bcrypt hash."""
    if not plain_password or not hashed_password:
        return False
    return bcrypt.checkpw(plain_password.encode("utf-8"), hashed_password.encode("utf-8"))


def create_access_token(
    user_id: UUID,
    role: str,
    settings: Settings,
    expires_delta: timedelta | None = None,
) -> str:
    """Create a signed JWT access token."""
    now = datetime.now(UTC)
    expire = now + (expires_delta or timedelta(minutes=settings.access_token_expire_minutes))
    payload: dict[str, Any] = {
        "sub": str(user_id),
        "role": role,
        "type": "access",
        "jti": str(uuid4()),
        "iat": int(now.timestamp()),
        "exp": int(expire.timestamp()),
    }
    return jwt.encode(payload, settings.jwt_secret_key, algorithm=settings.jwt_algorithm)


def create_refresh_token(
    user_id: UUID,
    role: str,
    settings: Settings,
    expires_delta: timedelta | None = None,
) -> tuple[str, str, datetime]:
    """Create a signed JWT refresh token and return (token, jti, expires_at)."""
    now = datetime.now(UTC)
    expire = now + (expires_delta or timedelta(days=settings.refresh_token_expire_days))
    jti = str(uuid4())
    payload: dict[str, Any] = {
        "sub": str(user_id),
        "role": role,
        "type": "refresh",
        "jti": jti,
        "iat": int(now.timestamp()),
        "exp": int(expire.timestamp()),
    }
    token = jwt.encode(payload, settings.jwt_secret_key, algorithm=settings.jwt_algorithm)
    return token, jti, expire


def decode_token(token: str, settings: Settings, expected_type: str) -> dict[str, Any]:
    """Decode and validate a JWT token and enforce its expected token type."""
    try:
        payload = jwt.decode(
            token,
            settings.jwt_secret_key,
            algorithms=[settings.jwt_algorithm],
        )
    except jwt.ExpiredSignatureError as exc:
        raise AppError(
            message="Token has expired.",
            code="token_expired",
            status_code=status.HTTP_401_UNAUTHORIZED,
        ) from exc
    except jwt.PyJWTError as exc:
        raise AppError(
            message="Invalid authentication token.",
            code="invalid_token",
            status_code=status.HTTP_401_UNAUTHORIZED,
        ) from exc

    if payload.get("type") != expected_type or not payload.get("sub") or not payload.get("jti"):
        raise AppError(
            message="Invalid token type or claims.",
            code="invalid_token",
            status_code=status.HTTP_401_UNAUTHORIZED,
        )
    return payload


def create_google_setup_token(
    *,
    google_sub: str,
    email: str,
    full_name: str,
    picture: str | None,
    settings: Settings,
    expires_minutes: int = 10,
) -> str:
    """Create a short-lived signed token holding verified Google claims for role selection."""
    now = datetime.now(UTC)
    expire = now + timedelta(minutes=expires_minutes)
    payload: dict[str, Any] = {
        "sub": google_sub,
        "email": email,
        "full_name": full_name,
        "picture": picture,
        "type": "google_setup",
        "jti": str(uuid4()),
        "iat": int(now.timestamp()),
        "exp": int(expire.timestamp()),
    }
    return jwt.encode(payload, settings.jwt_secret_key, algorithm=settings.jwt_algorithm)


def decode_google_setup_token(token: str, settings: Settings) -> dict[str, Any]:
    """Decode and validate a pending Google role-selection setup token."""
    claims = decode_token(token, settings, expected_type="google_setup")
    if not claims.get("email") or not claims.get("full_name"):
        raise AppError(
            message="Invalid Google onboarding token.",
            code="invalid_token",
            status_code=status.HTTP_401_UNAUTHORIZED,
        )
    return claims
