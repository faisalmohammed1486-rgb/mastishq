"""In-memory sliding-window rate limiter for authentication endpoints."""

import time
from collections import defaultdict, deque
from collections.abc import Callable
from threading import Lock

from fastapi import Request, status

from app.core.exceptions import AppError


class AuthRateLimiter:
    """Thread-safe sliding-window rate limiter keyed by scope and client IP."""

    def __init__(self, *, enabled: bool, max_attempts: int, window_seconds: int) -> None:
        self._enabled = enabled
        self._max_attempts = max_attempts
        self._window_seconds = window_seconds
        self._events: dict[tuple[str, str], deque[float]] = defaultdict(deque)
        self._lock = Lock()

    def check(self, scope: str, client_ip: str) -> None:
        """Record an attempt and raise AppError(429) if the window limit is exceeded."""
        if not self._enabled:
            return

        now = time.monotonic()
        cutoff = now - self._window_seconds
        key = (scope, client_ip)

        with self._lock:
            bucket = self._events[key]
            while bucket and bucket[0] <= cutoff:
                bucket.popleft()

            if len(bucket) >= self._max_attempts:
                retry_after = max(1, int(bucket[0] + self._window_seconds - now) + 1)
                raise AppError(
                    message="Too many authentication attempts. Please wait a moment and try again.",
                    code="rate_limit_exceeded",
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    headers={"Retry-After": str(retry_after)},
                )

            bucket.append(now)


def extract_client_ip(request: Request) -> str:
    """Resolve client IP address, honoring X-Forwarded-For behind reverse proxies."""
    forwarded = request.headers.get("X-Forwarded-For", "").strip()
    if forwarded:
        first_hop = forwarded.split(",")[0].strip()
        if first_hop:
            return first_hop
    if request.client and request.client.host:
        return request.client.host
    return "unknown"


def rate_limit_auth(scope: str) -> Callable[[Request], None]:
    """Build a FastAPI dependency enforcing rate limits on an authentication endpoint."""

    def _dependency(request: Request) -> None:
        limiter: AuthRateLimiter | None = getattr(request.app.state, "rate_limiter", None)
        if limiter is not None:
            limiter.check(scope, extract_client_ip(request))

    return _dependency
