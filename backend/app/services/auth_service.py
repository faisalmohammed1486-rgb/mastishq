"""Authentication, registration, token rotation, and logout service."""

from datetime import UTC, datetime
from uuid import UUID

from fastapi import status
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.core.config import Settings
from app.core.exceptions import AppError
from app.core.security import (
    create_access_token,
    create_refresh_token,
    decode_token,
    hash_password,
    verify_password,
)
from app.models import Caregiver, Patient, RefreshToken, User
from app.models.enums import UserRole
from app.schemas.auth import (
    AuthResponse,
    LoginRequest,
    RegisterRequest,
    TokenPairResponse,
    UserRead,
    UserUpdateRequest,
)
from app.services.audit_service import AuditService
from app.services.patient_service import seed_default_consents


class AuthService:
    """Handles user lifecycle, password verification, and JWT token sessions."""

    def __init__(self, db: Session, settings: Settings) -> None:
        self._db = db
        self._settings = settings
        self._audit = AuditService(db)

    def register(self, payload: RegisterRequest) -> AuthResponse:
        """Register a new user and create role-specific starter profile."""
        if (
            payload.role == UserRole.ADMINISTRATOR
            and not self._settings.allow_admin_registration
        ):
            raise AppError(
                message="Administrator self-registration is disabled.",
                code="admin_registration_disabled",
                status_code=status.HTTP_403_FORBIDDEN,
            )

        normalized_email = payload.email.lower().strip()
        existing = self._db.scalar(select(User).where(User.email == normalized_email))
        if existing is not None:
            raise AppError(
                message="An account with this email already exists.",
                code="email_already_registered",
                status_code=status.HTTP_409_CONFLICT,
            )

        user = User(
            email=normalized_email,
            password_hash=hash_password(payload.password),
            full_name=payload.full_name.strip(),
            role=payload.role.value,
            is_active=True,
        )
        self._db.add(user)
        self._db.flush()

        if payload.role == UserRole.CAREGIVER:
            self._db.add(
                Caregiver(
                    user_id=user.id,
                    phone_number=payload.phone_number,
                    relationship_title=payload.relationship_title,
                )
            )
        elif payload.role == UserRole.PATIENT:
            patient = Patient(
                user_id=user.id,
                created_by_user_id=user.id,
                display_name=user.full_name,
                preferred_name=user.full_name.split()[0],
            )
            self._db.add(patient)
            self._db.flush()
            seed_default_consents(self._db, patient.id, user.id)

        self._audit.record(
            action="auth.register",
            resource_type="user",
            actor_user_id=user.id,
            resource_id=user.id,
            details={"role": user.role},
            commit=False,
        )
        self._db.commit()

        loaded_user = self.get_user_by_id(user.id)
        tokens = self._issue_token_pair(loaded_user)
        return AuthResponse(tokens=tokens, user=UserRead.model_validate(loaded_user))

    def login(self, payload: LoginRequest) -> AuthResponse:
        """Authenticate credentials and issue an access + refresh token pair."""
        normalized_email = payload.email.lower().strip()
        user = self._db.scalar(
            select(User)
            .options(joinedload(User.caregiver_profile))
            .where(User.email == normalized_email)
        )
        if user is None or not verify_password(payload.password, user.password_hash):
            self._audit.record(
                action="auth.login",
                resource_type="user",
                status="failed",
                details={"email": normalized_email},
            )
            raise AppError(
                message="Invalid email or password.",
                code="invalid_credentials",
                status_code=status.HTTP_401_UNAUTHORIZED,
            )

        if not user.is_active:
            raise AppError(
                message="Account is inactive.",
                code="inactive_account",
                status_code=status.HTTP_403_FORBIDDEN,
            )

        tokens = self._issue_token_pair(user)
        self._audit.record(
            action="auth.login",
            resource_type="user",
            actor_user_id=user.id,
            resource_id=user.id,
        )
        return AuthResponse(tokens=tokens, user=UserRead.model_validate(user))

    def refresh(self, refresh_token: str) -> TokenPairResponse:
        """Validate and rotate an active refresh token."""
        claims = decode_token(refresh_token, self._settings, expected_type="refresh")
        jti = claims["jti"]
        user_id = UUID(claims["sub"])

        stored = self._db.scalar(select(RefreshToken).where(RefreshToken.token_jti == jti))
        now = datetime.now(UTC)
        if (
            stored is None
            or stored.revoked_at is not None
            or self._is_expired(stored.expires_at, now)
        ):
            raise AppError(
                message="Refresh token has been revoked or expired.",
                code="refresh_token_invalid",
                status_code=status.HTTP_401_UNAUTHORIZED,
            )

        user = self.get_user_by_id(user_id)
        if not user.is_active:
            raise AppError(
                message="Account is inactive.",
                code="inactive_account",
                status_code=status.HTTP_403_FORBIDDEN,
            )

        stored.revoked_at = now
        self._db.add(stored)
        tokens = self._issue_token_pair(user)
        self._audit.record(
            action="auth.refresh",
            resource_type="refresh_token",
            actor_user_id=user.id,
            resource_id=stored.id,
        )
        return tokens

    def logout(self, refresh_token: str, current_user: User) -> None:
        """Revoke the supplied refresh token so it can no longer mint access tokens."""
        claims = decode_token(refresh_token, self._settings, expected_type="refresh")
        jti = claims["jti"]
        stored = self._db.scalar(
            select(RefreshToken).where(
                RefreshToken.token_jti == jti,
                RefreshToken.user_id == current_user.id,
            )
        )
        if stored is not None and stored.revoked_at is None:
            stored.revoked_at = datetime.now(UTC)
            self._db.add(stored)

        self._audit.record(
            action="auth.logout",
            resource_type="user",
            actor_user_id=current_user.id,
            resource_id=current_user.id,
        )

    def get_user_by_id(self, user_id: UUID) -> User:
        """Fetch an active user with profile relationships."""
        user = self._db.scalar(
            select(User)
            .options(joinedload(User.caregiver_profile))
            .where(User.id == user_id)
        )
        if user is None:
            raise AppError(
                message="User not found.",
                code="user_not_found",
                status_code=status.HTTP_404_NOT_FOUND,
            )
        return user

    def update_profile(self, user: User, payload: UserUpdateRequest) -> UserRead:
        """Update current user profile metadata."""
        if payload.full_name is not None:
            user.full_name = payload.full_name.strip()

        if user.caregiver_profile is not None:
            if payload.relationship_title is not None:
                user.caregiver_profile.relationship_title = payload.relationship_title
            if payload.phone_number is not None:
                user.caregiver_profile.phone_number = payload.phone_number
            if payload.organization is not None:
                user.caregiver_profile.organization = payload.organization

        self._db.add(user)
        self._audit.record(
            action="user.profile_update",
            resource_type="user",
            actor_user_id=user.id,
            resource_id=user.id,
        )
        refreshed = self.get_user_by_id(user.id)
        return UserRead.model_validate(refreshed)

    def _issue_token_pair(self, user: User) -> TokenPairResponse:
        access = create_access_token(user.id, user.role, self._settings)
        refresh, jti, expires_at = create_refresh_token(user.id, user.role, self._settings)
        self._db.add(
            RefreshToken(
                user_id=user.id,
                token_jti=jti,
                expires_at=expires_at,
            )
        )
        self._db.commit()
        return TokenPairResponse(
            access_token=access,
            refresh_token=refresh,
            expires_in=self._settings.access_token_expire_minutes * 60,
        )

    @staticmethod
    def _is_expired(expires_at: datetime, now: datetime) -> bool:
        comparable = expires_at if expires_at.tzinfo is not None else expires_at.replace(tzinfo=UTC)
        return comparable <= now
