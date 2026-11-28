"""Authentication, Google Sign-In, cookie session, and current-user profile endpoints."""

from typing import Annotated

from fastapi import APIRouter, Body, Depends, Request, Response, status

from app.api.deps import get_app_settings, get_auth_service, get_current_user
from app.core.config import Settings
from app.core.cookies import clear_auth_cookies, set_auth_cookies
from app.core.exceptions import AppError
from app.core.rate_limit import rate_limit_auth
from app.models import User
from app.schemas.auth import (
    AuthResponse,
    GoogleAuthRequest,
    GoogleAuthResponse,
    GoogleCompleteRequest,
    LoginRequest,
    LogoutRequest,
    RefreshRequest,
    RegisterRequest,
    TokenPairResponse,
    UserRead,
    UserUpdateRequest,
)
from app.services.auth_service import AuthService

router = APIRouter(prefix="/auth", tags=["Authentication"])


def _maybe_set_cookies(
    response: Response,
    request: Request,
    settings: Settings,
    tokens: TokenPairResponse | None,
) -> None:
    if settings.use_cookie_auth and tokens is not None:
        set_auth_cookies(response, request, settings, tokens)


@router.post(
    "/register",
    response_model=AuthResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Register a new user account",
    dependencies=[Depends(rate_limit_auth("register"))],
)
async def register(
    payload: RegisterRequest,
    request: Request,
    response: Response,
    settings: Annotated[Settings, Depends(get_app_settings)],
    auth_service: Annotated[AuthService, Depends(get_auth_service)],
) -> AuthResponse:
    """Register a Patient, Caregiver, or (when enabled) Administrator account."""
    result = auth_service.register(payload)
    _maybe_set_cookies(response, request, settings, result.tokens)
    return result


@router.post(
    "/login",
    response_model=AuthResponse,
    summary="Authenticate with email and password",
    dependencies=[Depends(rate_limit_auth("login"))],
)
async def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    settings: Annotated[Settings, Depends(get_app_settings)],
    auth_service: Annotated[AuthService, Depends(get_auth_service)],
) -> AuthResponse:
    """Verify credentials and issue access and refresh tokens."""
    result = auth_service.login(payload)
    _maybe_set_cookies(response, request, settings, result.tokens)
    return result


@router.post(
    "/google",
    response_model=GoogleAuthResponse,
    summary="Authenticate or begin onboarding with a Google ID token",
    dependencies=[Depends(rate_limit_auth("google"))],
)
async def google_sign_in(
    payload: GoogleAuthRequest,
    request: Request,
    response: Response,
    settings: Annotated[Settings, Depends(get_app_settings)],
    auth_service: Annotated[AuthService, Depends(get_auth_service)],
) -> GoogleAuthResponse:
    """Verify Google ID token server-side, link by email, or prompt role for new users."""
    result = auth_service.authenticate_with_google(payload)
    _maybe_set_cookies(response, request, settings, result.tokens)
    return result


@router.post(
    "/google/complete",
    response_model=AuthResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Complete first-time Google Sign-In after selecting a role",
    dependencies=[Depends(rate_limit_auth("google"))],
)
async def google_complete_registration(
    payload: GoogleCompleteRequest,
    request: Request,
    response: Response,
    settings: Annotated[Settings, Depends(get_app_settings)],
    auth_service: Annotated[AuthService, Depends(get_auth_service)],
) -> AuthResponse:
    """Create account and starter profile for a first-time Google Sign-In user."""
    result = auth_service.complete_google_registration(payload)
    _maybe_set_cookies(response, request, settings, result.tokens)
    return result


@router.post(
    "/refresh",
    response_model=TokenPairResponse,
    summary="Rotate refresh token and issue a new token pair",
)
async def refresh_tokens(
    request: Request,
    response: Response,
    settings: Annotated[Settings, Depends(get_app_settings)],
    auth_service: Annotated[AuthService, Depends(get_auth_service)],
    payload: Annotated[RefreshRequest | None, Body()] = None,
) -> TokenPairResponse:
    """Validate and rotate an active refresh token from JSON body or HttpOnly cookie."""
    token = (payload.refresh_token if payload else None) or request.cookies.get(
        settings.refresh_cookie_name
    )
    if not token:
        raise AppError(
            message="Refresh token was not provided.",
            code="refresh_token_missing",
            status_code=status.HTTP_401_UNAUTHORIZED,
        )
    result = auth_service.refresh(token)
    _maybe_set_cookies(response, request, settings, result)
    return result


@router.post(
    "/logout",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Revoke refresh token and end session",
)
async def logout(
    request: Request,
    response: Response,
    current_user: Annotated[User, Depends(get_current_user)],
    settings: Annotated[Settings, Depends(get_app_settings)],
    auth_service: Annotated[AuthService, Depends(get_auth_service)],
    payload: Annotated[LogoutRequest | None, Body()] = None,
) -> None:
    """Revoke the provided or cookied refresh token and clear session cookies."""
    token = (payload.refresh_token if payload else None) or request.cookies.get(
        settings.refresh_cookie_name
    )
    auth_service.logout(token, current_user)
    clear_auth_cookies(response, request, settings)


@router.get(
    "/me",
    response_model=UserRead,
    summary="Get current authenticated user profile",
)
async def get_me(
    current_user: Annotated[User, Depends(get_current_user)],
) -> UserRead:
    """Return the authenticated user's profile and role."""
    return UserRead.model_validate(current_user)


@router.patch(
    "/me",
    response_model=UserRead,
    summary="Update current user profile",
)
async def update_me(
    payload: UserUpdateRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    auth_service: Annotated[AuthService, Depends(get_auth_service)],
) -> UserRead:
    """Update editable fields on the authenticated user's profile."""
    return auth_service.update_profile(current_user, payload)
