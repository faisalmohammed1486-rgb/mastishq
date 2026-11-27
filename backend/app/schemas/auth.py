"""Pydantic schemas for authentication, tokens, and user profiles."""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field

from app.models.enums import UserRole


class RegisterRequest(BaseModel):
    """User registration payload."""

    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    full_name: str = Field(min_length=2, max_length=200)
    role: UserRole = Field(default=UserRole.CAREGIVER)
    relationship_title: str | None = Field(default=None, max_length=100)
    phone_number: str | None = Field(default=None, max_length=40)


class LoginRequest(BaseModel):
    """Email/password login payload."""

    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class RefreshRequest(BaseModel):
    """Refresh token rotation payload."""

    refresh_token: str = Field(min_length=10)


class LogoutRequest(BaseModel):
    """Logout payload revoking the provided refresh token."""

    refresh_token: str = Field(min_length=10)


class UserUpdateRequest(BaseModel):
    """Self-service user profile update payload."""

    full_name: str | None = Field(default=None, min_length=2, max_length=200)
    relationship_title: str | None = Field(default=None, max_length=100)
    phone_number: str | None = Field(default=None, max_length=40)
    organization: str | None = Field(default=None, max_length=150)


class CaregiverProfileRead(BaseModel):
    """Caregiver profile metadata attached to a User."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    phone_number: str | None = None
    relationship_title: str | None = None
    organization: str | None = None


class UserRead(BaseModel):
    """Public user representation (never exposes password hashes)."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    email: EmailStr
    full_name: str
    role: str
    is_active: bool
    created_at: datetime
    updated_at: datetime
    caregiver_profile: CaregiverProfileRead | None = None


class TokenPairResponse(BaseModel):
    """Issued access and refresh JWT pair."""

    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int


class AuthResponse(BaseModel):
    """Combined authentication response with tokens and user info."""

    tokens: TokenPairResponse
    user: UserRead
