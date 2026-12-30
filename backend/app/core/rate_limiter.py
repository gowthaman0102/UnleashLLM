"""Thread-safe bounded sliding-window rate limiter for authentication endpoints."""

from __future__ import annotations

from collections import deque
import threading
import time

from fastapi import HTTPException, status

from app.core.config import settings


class SlidingWindowRateLimiter:
    """In-memory per-key sliding-window rate limiter with bounded bucket eviction."""

    def __init__(self, *, max_keys: int = 10000) -> None:
        self._lock = threading.Lock()
        self._buckets: dict[str, deque[float]] = {}
        self._max_keys = max_keys

    def reset(self) -> None:
        """Clear all recorded request buckets."""
        with self._lock:
            self._buckets.clear()

    def check_and_record(
        self,
        key: str,
        *,
        limit: int | None = None,
        window_seconds: int = 60,
    ) -> None:
        """Enforce rate limit for key or raise HTTP 429 with Retry-After."""
        effective_limit = limit or settings.auth_rate_limit_per_minute
        now = time.monotonic()
        cutoff = now - window_seconds
        with self._lock:
            if len(self._buckets) >= self._max_keys and key not in self._buckets:
                # Evict stale keys to keep memory bounded
                stale_keys = [
                    k for k, dq in self._buckets.items() if not dq or dq[-1] < cutoff
                ]
                for k in stale_keys:
                    self._buckets.pop(k, None)
                if len(self._buckets) >= self._max_keys:
                    oldest = next(iter(self._buckets))
                    self._buckets.pop(oldest, None)

            dq = self._buckets.setdefault(key, deque())
            while dq and dq[0] <= cutoff:
                dq.popleft()
            if len(dq) >= effective_limit:
                retry_after = max(1, int(window_seconds - (now - dq[0])) + 1)
                raise HTTPException(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    detail="Too many authentication requests. Please try again shortly.",
                    headers={"Retry-After": str(retry_after)},
                )
            dq.append(now)


auth_rate_limiter = SlidingWindowRateLimiter()
