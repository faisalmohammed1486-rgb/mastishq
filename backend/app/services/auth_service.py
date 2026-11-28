"""Authentication, registration, Google OAuth linking, token rotation, and logout service."""

from datetime import UTC, datetime
from uuid import UUID

from fastapi import status
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.core.config import Settings
from app.core.exceptions import AppError
from app.core.security import (
    create_access_token,
    create_google_setup_token,
    create_refresh_token,
    decode_google_setup_token,
    decode_token,
    hash_password,
    verify_password,
)
from app.models import Caregiver, Patient, RefreshToken, User
from app.models.enums import UserRole
from app.schemas.auth import (
    AuthResponse,
    GoogleAuthRequest,
    GoogleAuthResponse,
    GoogleCompleteRequest,
    GoogleProfilePreview,
    LoginRequest,
    RegisterRequest,
    TokenPairResponse,
    UserRead,
    UserUpdateRequest,
)
from app.services.audit_service import AuditService
from app.services.google_verifier import GoogleClaims, GoogleTokenVerifierProtocol
from app.services.patient_service import seed_default_consents


class AuthService:
    """Handles user lifecycle, password/Google authentication, and JWT token sessions."""

    def __init__(
        self,
        db: Session,
        settings: Settings,
        google_verifier: GoogleTokenVerifierProtocol | None = None,
    ) -> None:
        self._db = db
        self._settings = settings
        self._audit = AuditService(db)
        self._google_verifier = google_verifier

    def register(self, payload: RegisterRequest) -> AuthResponse:
        """Register a new user and create role-specific starter profile."""
        self._ensure_role_allowed(payload.role)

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
            auth_provider="local",
            full_name=payload.full_name.strip(),
            role=payload.role.value,
            is_active=True,
        )
        self._db.add(user)
        self._db.flush()

        self._create_role_profile(
            user=user,
            role=payload.role,
            relationship_title=payload.relationship_title,
            phone_number=payload.phone_number,
        )

        self._audit.record(
            action="auth.register",
            resource_type="user",
            actor_user_id=user.id,
            resource_id=user.id,
            details={"role": user.role, "provider": "local"},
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
        if user is not None and not user.password_hash:
            self._audit.record(
                action="auth.login",
                resource_type="user",
                status="failed",
                details={"email": normalized_email, "reason": "google_only_account"},
            )
            raise AppError(
                message="This account uses Google Sign-In. Please click 'Continue with Google'.",
                code="google_account_requires_oauth",
                status_code=status.HTTP_401_UNAUTHORIZED,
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

    def authenticate_with_google(self, payload: GoogleAuthRequest) -> GoogleAuthResponse:
        """Verify a Google ID token server-side, link or log in existing users, or prompt role."""
        if self._google_verifier is None:
            raise AppError(
                message="Google authentication service is unavailable.",
                code="google_auth_not_configured",
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            )

        claims = self._google_verifier.verify(payload.id_token)
        existing = self._find_user_for_google(claims)
        if existing is not None:
            auth = self._login_and_link_google_user(existing, claims)
            return GoogleAuthResponse(
                status="authenticated",
                tokens=auth.tokens,
                user=auth.user,
            )

        if payload.role is not None:
            auth = self._create_google_user(
                claims=claims,
                role=payload.role,
                relationship_title=payload.relationship_title,
                phone_number=payload.phone_number,
            )
            return GoogleAuthResponse(
                status="authenticated",
                tokens=auth.tokens,
                user=auth.user,
            )

        setup_token = create_google_setup_token(
            google_sub=claims.sub,
            email=claims.email,
            full_name=claims.full_name,
            picture=claims.picture,
            settings=self._settings,
        )
        return GoogleAuthResponse(
            status="role_required",
            setup_token=setup_token,
            google_profile=GoogleProfilePreview(
                email=claims.email,
                full_name=claims.full_name,
                picture=claims.picture,
            ),
        )

    def complete_google_registration(self, payload: GoogleCompleteRequest) -> AuthResponse:
        """Complete first-time Google sign-in after the user selects Caregiver or Patient."""
        token_claims = decode_google_setup_token(payload.setup_token, self._settings)
        claims = GoogleClaims(
            sub=str(token_claims["sub"]),
            email=str(token_claims["email"]).lower().strip(),
            email_verified=True,
            full_name=str(token_claims["full_name"]).strip(),
            picture=token_claims.get("picture"),
        )
        existing = self._find_user_for_google(claims)
        if existing is not None:
            return self._login_and_link_google_user(existing, claims)

        return self._create_google_user(
            claims=claims,
            role=payload.role,
            relationship_title=payload.relationship_title,
            phone_number=payload.phone_number,
        )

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

    def logout(self, refresh_token: str | None, current_user: User) -> None:
        """Revoke the supplied refresh token so it can no longer mint access tokens."""
        if refresh_token:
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

    def _ensure_role_allowed(self, role: UserRole) -> None:
        if role == UserRole.ADMINISTRATOR and not self._settings.allow_admin_registration:
            raise AppError(
                message="Administrator self-registration is disabled.",
                code="admin_registration_disabled",
                status_code=status.HTTP_403_FORBIDDEN,
            )

    def _create_role_profile(
        self,
        *,
        user: User,
        role: UserRole,
        relationship_title: str | None = None,
        phone_number: str | None = None,
    ) -> None:
        if role == UserRole.CAREGIVER:
            self._db.add(
                Caregiver(
                    user_id=user.id,
                    phone_number=phone_number,
                    relationship_title=relationship_title,
                )
            )
        elif role == UserRole.PATIENT:
            patient = Patient(
                user_id=user.id,
                created_by_user_id=user.id,
                display_name=user.full_name,
                preferred_name=user.full_name.split()[0],
            )
            self._db.add(patient)
            self._db.flush()
            seed_default_consents(self._db, patient.id, user.id)

    def _find_user_for_google(self, claims: GoogleClaims) -> User | None:
        user = self._db.scalar(
            select(User)
            .options(joinedload(User.caregiver_profile))
            .where(User.google_sub == claims.sub)
        )
        if user is not None:
            return user
        return self._db.scalar(
            select(User)
            .options(joinedload(User.caregiver_profile))
            .where(User.email == claims.email)
        )

    def _login_and_link_google_user(self, user: User, claims: GoogleClaims) -> AuthResponse:
        if not user.is_active:
            raise AppError(
                message="Account is inactive.",
                code="inactive_account",
                status_code=status.HTTP_403_FORBIDDEN,
            )

        linked = False
        if not user.google_sub:
            user.google_sub = claims.sub
            user.auth_provider = "local,google" if user.password_hash else "google"
            self._db.add(user)
            linked = True

        tokens = self._issue_token_pair(user)
        self._audit.record(
            action="auth.google_login",
            resource_type="user",
            actor_user_id=user.id,
            resource_id=user.id,
            details={"linked_by_email": linked},
        )
        loaded_user = self.get_user_by_id(user.id)
        return AuthResponse(tokens=tokens, user=UserRead.model_validate(loaded_user))

    def _create_google_user(
        self,
        *,
        claims: GoogleClaims,
        role: UserRole,
        relationship_title: str | None = None,
        phone_number: str | None = None,
    ) -> AuthResponse:
        self._ensure_role_allowed(role)
        user = User(
            email=claims.email,
            password_hash=None,
            google_sub=claims.sub,
            auth_provider="google",
            full_name=claims.full_name,
            role=role.value,
            is_active=True,
        )
        self._db.add(user)
        self._db.flush()

        self._create_role_profile(
            user=user,
            role=role,
            relationship_title=relationship_title,
            phone_number=phone_number,
        )
        self._audit.record(
            action="auth.google_register",
            resource_type="user",
            actor_user_id=user.id,
            resource_id=user.id,
            details={"role": user.role, "provider": "google"},
            commit=False,
        )
        self._db.commit()

        loaded_user = self.get_user_by_id(user.id)
        tokens = self._issue_token_pair(loaded_user)
        return AuthResponse(tokens=tokens, user=UserRead.model_validate(loaded_user))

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
