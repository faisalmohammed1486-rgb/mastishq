"""Secure HttpOnly cookie helpers for optional cookie-based authentication."""

from fastapi import Request, Response

from app.core.config import Settings
from app.schemas.auth import TokenPairResponse


def is_https_request(request: Request) -> bool:
    """Return True if the request arrived over HTTPS or an HTTPS reverse proxy."""
    forwarded_proto = request.headers.get("X-Forwarded-Proto", "").split(",")[0].strip().lower()
    if forwarded_proto:
        return forwarded_proto == "https"
    return request.url.scheme == "https"


def resolve_cookie_secure(request: Request, settings: Settings) -> bool:
    """Determine whether auth cookies must carry the Secure attribute."""
    if settings.cookie_secure is not None:
        return settings.cookie_secure
    if settings.app_env in {"production", "staging"}:
        return True
    return is_https_request(request)


def set_auth_cookies(
    response: Response,
    request: Request,
    settings: Settings,
    tokens: TokenPairResponse,
) -> None:
    """Write HttpOnly access and refresh JWT cookies when cookie auth is enabled."""
    secure = resolve_cookie_secure(request, settings)
    cookie_kwargs: dict[str, object] = {
        "httponly": True,
        "secure": secure,
        "samesite": settings.cookie_samesite,
    }
    if settings.cookie_domain:
        cookie_kwargs["domain"] = settings.cookie_domain

    response.set_cookie(
        key=settings.access_cookie_name,
        value=tokens.access_token,
        max_age=settings.access_token_expire_minutes * 60,
        path="/",
        **cookie_kwargs,  # type: ignore[arg-type]
    )
    response.set_cookie(
        key=settings.refresh_cookie_name,
        value=tokens.refresh_token,
        max_age=settings.refresh_token_expire_days * 86400,
        path=f"{settings.api_v1_prefix}/auth",
        **cookie_kwargs,  # type: ignore[arg-type]
    )


def clear_auth_cookies(response: Response, request: Request, settings: Settings) -> None:
    """Delete access and refresh cookies on logout or invalid refresh."""
    secure = resolve_cookie_secure(request, settings)
    common: dict[str, object] = {
        "httponly": True,
        "secure": secure,
        "samesite": settings.cookie_samesite,
    }
    if settings.cookie_domain:
        common["domain"] = settings.cookie_domain

    response.delete_cookie(key=settings.access_cookie_name, path="/", **common)  # type: ignore[arg-type]
    response.delete_cookie(
        key=settings.refresh_cookie_name,
        path=f"{settings.api_v1_prefix}/auth",
        **common,  # type: ignore[arg-type]
    )
