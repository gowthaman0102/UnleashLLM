"""Thread-safe in-memory and Redis-backed sliding-window rate limiting."""

from __future__ import annotations

from collections import deque
import logging
import threading
import time
from typing import Any
from uuid import uuid4

from fastapi import HTTPException, status
import redis
from redis.exceptions import RedisError

from app.core.config import settings

logger = logging.getLogger(__name__)

_REDIS_SLIDING_WINDOW_LUA = """
local key = KEYS[1]
local now_ms = tonumber(ARGV[1])
local window_ms = tonumber(ARGV[2])
local limit = tonumber(ARGV[3])
local member = ARGV[4]
local cutoff = now_ms - window_ms

redis.call('ZREMRANGEBYSCORE', key, '-inf', cutoff)
local current_count = redis.call('ZCARD', key)
if current_count >= limit then
  local oldest = redis.call('ZRANGE', key, 0, 0, 'WITHSCORES')
  local retry_after = 1
  if oldest[2] then
    retry_after = math.max(1, math.floor((window_ms - (now_ms - tonumber(oldest[2]))) / 1000) + 1)
  end
  return {0, retry_after}
end

redis.call('ZADD', key, now_ms, member)
redis.call('PEXPIRE', key, window_ms + 1000)
return {1, 0}
"""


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


class RedisSlidingWindowRateLimiter:
    """Distributed Redis sorted-set sliding-window rate limiter."""

    def __init__(
        self,
        redis_client: redis.Redis,
        *,
        key_prefix: str = "terratrace:ratelimit:",
    ) -> None:
        self._client = redis_client
        self._key_prefix = key_prefix
        self._script = self._client.register_script(_REDIS_SLIDING_WINDOW_LUA)

    def reset(self) -> None:
        """Delete rate-limit keys under prefix (intended for test cleanup)."""
        try:
            keys = list(self._client.scan_iter(match=f"{self._key_prefix}*", count=200))
            if keys:
                self._client.delete(*keys)
        except (RedisError, OSError):
            pass

    def ping(self) -> bool:
        """Verify Redis connectivity."""
        return bool(self._client.ping())

    def check_and_record(
        self,
        key: str,
        *,
        limit: int | None = None,
        window_seconds: int = 60,
    ) -> None:
        """Atomically check and record key in Redis or raise HTTP 429."""
        effective_limit = limit or settings.auth_rate_limit_per_minute
        now_ms = int(time.time() * 1000)
        window_ms = max(1, int(window_seconds)) * 1000
        member = f"{now_ms}:{uuid4().hex}"
        redis_key = f"{self._key_prefix}{key}"

        result: Any = self._script(
            keys=[redis_key],
            args=[now_ms, window_ms, effective_limit, member],
        )
        allowed = int(result[0]) if isinstance(result, (list, tuple)) else 1
        retry_after = int(result[1]) if isinstance(result, (list, tuple)) else 1
        if allowed == 0:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Too many authentication requests. Please try again shortly.",
                headers={"Retry-After": str(max(1, retry_after))},
            )


class AdaptiveRateLimiter:
    """Rate limiter supporting in-process memory and distributed Redis backends."""

    def __init__(self) -> None:
        self._memory = SlidingWindowRateLimiter()
        self._lock = threading.Lock()
        self._redis_url_cached: str | None = None
        self._redis_limiter: RedisSlidingWindowRateLimiter | None = None

    def _active_mode(self) -> str:
        mode = settings.rate_limit_backend
        if mode == "memory":
            return "memory"
        if mode == "redis":
            return "redis"
        return "redis" if settings.redis_url else "memory"

    def _get_redis_limiter(self) -> RedisSlidingWindowRateLimiter | None:
        if not settings.redis_url:
            return None
        with self._lock:
            if (
                self._redis_limiter is None
                or self._redis_url_cached != settings.redis_url
            ):
                client = redis.Redis.from_url(
                    settings.redis_url,
                    socket_connect_timeout=2.0,
                    socket_timeout=2.0,
                    decode_responses=True,
                )
                self._redis_limiter = RedisSlidingWindowRateLimiter(client)
                self._redis_url_cached = settings.redis_url
            return self._redis_limiter

    def reset(self) -> None:
        """Reset rate-limit state for tests without failing if Redis is absent."""
        self._memory.reset()
        if self._active_mode() == "redis":
            limiter = self._get_redis_limiter()
            if limiter is not None:
                limiter.reset()

    def check_health(self) -> dict[str, object]:
        """Return sanitized Redis rate-limiter status for readiness checks."""
        if not settings.redis_url and settings.rate_limit_backend == "memory":
            return {
                "configured": False,
                "status": "disabled",
                "backend": "memory",
                "detail": "In-process memory rate limiting active.",
            }
        if not settings.redis_url:
            return {
                "configured": False,
                "status": "disabled",
                "backend": "memory",
                "detail": "REDIS_URL not configured; using per-process rate limiting.",
            }
        try:
            limiter = self._get_redis_limiter()
            if limiter is not None and limiter.ping():
                return {
                    "configured": True,
                    "status": "healthy",
                    "backend": "redis",
                    "detail": "Redis PING succeeded.",
                }
        except (RedisError, OSError) as exc:
            logger.warning(
                "Redis health check failed (%s).",
                type(exc).__name__,
                extra={"exception_type": type(exc).__name__},
            )
            return {
                "configured": True,
                "status": "unhealthy",
                "backend": "redis",
                "detail": "Redis connection failed.",
            }
        return {
            "configured": True,
            "status": "unhealthy",
            "backend": "redis",
            "detail": "Redis client unavailable.",
        }

    def check_and_record(
        self,
        key: str,
        *,
        limit: int | None = None,
        window_seconds: int = 60,
    ) -> None:
        """Enforce rate limit via Redis when configured, with safe fallback or fail-closed."""
        if self._active_mode() == "redis":
            limiter = self._get_redis_limiter()
            if limiter is not None:
                try:
                    limiter.check_and_record(
                        key, limit=limit, window_seconds=window_seconds
                    )
                    return
                except HTTPException:
                    raise
                except (RedisError, OSError) as exc:
                    logger.warning(
                        "Redis rate limiter unavailable (%s).",
                        type(exc).__name__,
                        extra={"exception_type": type(exc).__name__},
                    )
                    if settings.rate_limit_fail_closed:
                        raise HTTPException(
                            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                            detail="Authentication rate-limit service temporarily unavailable.",
                        ) from exc
        self._memory.check_and_record(key, limit=limit, window_seconds=window_seconds)


auth_rate_limiter = AdaptiveRateLimiter()
