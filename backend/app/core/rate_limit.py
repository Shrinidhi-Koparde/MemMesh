"""Thread-safe sliding-window rate limiter for authentication and API routes."""

from collections import defaultdict, deque
from threading import Lock
import time

from fastapi import HTTPException, Request, status


class SlidingWindowRateLimiter:
    """In-memory per-key sliding window limiter."""

    def __init__(self) -> None:
        self._events: dict[str, deque[float]] = defaultdict(deque)
        self._lock = Lock()

    def reset(self) -> None:
        """Clear all recorded timestamps (primarily for isolated tests)."""
        with self._lock:
            self._events.clear()

    def check(self, key: str, limit: int, window_seconds: int = 60) -> tuple[bool, int]:
        """Record a request and return (allowed, retry_after_seconds)."""
        now = time.monotonic()
        cutoff = now - window_seconds
        with self._lock:
            bucket = self._events[key]
            while bucket and bucket[0] <= cutoff:
                bucket.popleft()
            if len(bucket) >= limit:
                retry_after = max(1, int(bucket[0] + window_seconds - now) + 1)
                return False, retry_after
            bucket.append(now)
            return True, 0


rate_limiter = SlidingWindowRateLimiter()


def client_identifier(request: Request) -> str:
    """Use direct peer address as primary key; avoid trusting spoofable X-Forwarded-For alone."""
    peer = request.client.host if request.client and request.client.host else "unknown"
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        # Take the rightmost hop appended by the reverse proxy rather than spoofable leftmost value
        proxy_client = forwarded.split(",")[-1].strip()
        return f"{peer}:{proxy_client}"
    return peer


def enforce_rate_limit(
    request: Request,
    scope: str,
    limit: int,
    window_seconds: int = 60,
    extra_key: str | None = None,
) -> None:
    """Raise HTTP 429 if the caller exceeds the configured request rate."""
    ip_key = f"{scope}:ip:{client_identifier(request)}"
    allowed, retry_after = rate_limiter.check(key=ip_key, limit=limit, window_seconds=window_seconds)
    if not allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Rate limit exceeded. Please retry later.",
            headers={"Retry-After": str(retry_after)},
        )
    if extra_key:
        ident_key = f"{scope}:id:{extra_key.strip().lower()}"
        allowed_id, retry_id = rate_limiter.check(key=ident_key, limit=limit, window_seconds=window_seconds)
        if not allowed_id:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Rate limit exceeded. Please retry later.",
                headers={"Retry-After": str(retry_id)},
            )
