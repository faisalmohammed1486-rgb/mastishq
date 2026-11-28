"""Server-side verification for Google Identity Services (OpenID Connect) ID tokens."""

from dataclasses import dataclass
from typing import Protocol

from fastapi import status
from google.auth.exceptions import GoogleAuthError
from google.auth.transport import requests as google_requests
from google.oauth2 import id_token as google_id_token

from app.core.config import Settings
from app.core.exceptions import AppError

_VALID_GOOGLE_ISSUERS = frozenset({"accounts.google.com", "https://accounts.google.com"})


@dataclass(frozen=True)
class GoogleClaims:
    """Verified identity claims extracted from a Google ID token."""

    sub: str
    email: str
    email_verified: bool
    full_name: str
    picture: str | None = None


class GoogleTokenVerifierProtocol(Protocol):
    """Contract for verifying a Google ID token server-side."""

    def verify(self, token: str) -> GoogleClaims:
        """Verify token signature, issuer, audience, and expiry and return claims."""


class GoogleOAuthVerifier:
    """Verifies Google ID tokens against Google's public keys and GOOGLE_CLIENT_ID."""

    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._transport = google_requests.Request()

    def verify(self, token: str) -> GoogleClaims:
        """Validate a Google ID token server-side and return verified user claims."""
        client_id = self._settings.google_client_id.strip()
        if not client_id:
            raise AppError(
                message=(
                    "Google sign-in is not configured on the server. "
                    "Set GOOGLE_CLIENT_ID in backend/.env."
                ),
                code="google_auth_not_configured",
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            )

        try:
            payload = google_id_token.verify_oauth2_token(
                token,
                self._transport,
                audience=client_id,
            )
        except (ValueError, GoogleAuthError) as exc:
            raise AppError(
                message="Google sign-in could not be verified or has expired. Please try again.",
                code="invalid_google_token",
                status_code=status.HTTP_401_UNAUTHORIZED,
            ) from exc

        issuer = str(payload.get("iss") or "")
        if issuer not in _VALID_GOOGLE_ISSUERS:
            raise AppError(
                message="Invalid Google token issuer.",
                code="invalid_google_token",
                status_code=status.HTTP_401_UNAUTHORIZED,
            )

        sub = str(payload.get("sub") or "").strip()
        email = str(payload.get("email") or "").strip().lower()
        email_verified = bool(payload.get("email_verified"))
        if not sub or not email:
            raise AppError(
                message="Google account information is incomplete.",
                code="invalid_google_token",
                status_code=status.HTTP_401_UNAUTHORIZED,
            )
        if not email_verified:
            raise AppError(
                message="Your Google email address is not verified.",
                code="google_email_unverified",
                status_code=status.HTTP_403_FORBIDDEN,
            )

        raw_name = str(payload.get("name") or "").strip()
        fallback_name = email.split("@", 1)[0].replace(".", " ").strip() or "Masthishq User"
        full_name = raw_name if len(raw_name) >= 2 else f"{fallback_name} User"
        picture = payload.get("picture")
        return GoogleClaims(
            sub=sub,
            email=email,
            email_verified=email_verified,
            full_name=full_name[:200],
            picture=str(picture) if picture else None,
        )
