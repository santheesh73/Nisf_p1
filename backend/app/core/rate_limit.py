"""Rate limiting: atomic Redis fixed windows (MULTI/EXEC) with an in-memory fallback.

Identity is the authenticated user id when a valid token is present, otherwise the client IP
(X-Forwarded-For is honoured only from ``TRUSTED_PROXIES``).
"""

import logging
import threading
import time
from collections import defaultdict
from collections.abc import Callable
from dataclasses import dataclass

from fastapi import Request, Response
from redis.exceptions import RedisError

from app.core.auth import peek_user_id
from app.core.config import get_settings
from app.core.exceptions import RateLimitExceededError, ServiceUnavailableError
from app.core.net import client_ip
from app.core.redis_client import get_redis, mark_redis_failed

logger = logging.getLogger(__name__)

# (limit, window_seconds-multiplier handled via settings) per action, by environment.
_LOCAL_LIMITS = {"generate": 200, "optimize": 100, "score": 600, "feedback": 1000}
_PROD_LIMITS = {"generate": 20, "optimize": 10, "score": 60, "feedback": 100}


@dataclass(frozen=True)
class RateLimitResult:
    allowed: bool
    limit: int
    remaining: int
    reset_seconds: int

    def headers(self) -> dict[str, str]:
        headers = {
            "X-RateLimit-Limit": str(self.limit),
            "X-RateLimit-Remaining": str(max(0, self.remaining)),
            "X-RateLimit-Reset": str(self.reset_seconds),
        }
        if not self.allowed:
            headers["Retry-After"] = str(max(1, self.reset_seconds))
        return headers


class RateLimiter:
    def __init__(self) -> None:
        self._memory: dict[str, tuple[int, int]] = defaultdict(lambda: (0, 0))  # key -> (bucket, count)
        self._lock = threading.Lock()

    # -- configuration ----------------------------------------------------------------
    def limits(self) -> dict[str, tuple[int, int]]:
        settings = get_settings()
        table = _PROD_LIMITS if settings.is_production else _LOCAL_LIMITS
        window = settings.rate_limit_window_seconds
        limits = {action: (limit, window) for action, limit in table.items()}
        limits["login"] = (settings.auth_rate_limit_attempts, settings.auth_rate_limit_window_seconds)
        limits["register"] = (settings.auth_rate_limit_attempts, settings.auth_rate_limit_window_seconds)
        return limits

    # -- identity ---------------------------------------------------------------------
    def identity(self, request: Request, action: str) -> str:
        if action in {"login", "register"}:
            return f"ip:{client_ip(request)}"  # brute-force protection is always per IP
        user_id = peek_user_id(request)
        return f"user:{user_id}" if user_id else f"ip:{client_ip(request)}"

    # -- core -------------------------------------------------------------------------
    def check(self, request: Request, action: str) -> RateLimitResult | None:
        if not get_settings().rate_limit_enabled:
            return None
        limit, window = self.limits().get(action, (0, 0))
        if limit <= 0:
            return None
        key = f"rate_limit:{action}:{self.identity(request, action)}"
        result = self._hit_redis(key, limit, window)
        if result is None:
            if get_settings().rate_limit_redis_required:
                # Per-process memory counters would multiply the limit by the number of replicas.
                logger.error("rate_limit_backend_unavailable", extra={"stage": "http", "action": action})
                raise ServiceUnavailableError(
                    "Request limiting is temporarily unavailable. Please retry shortly.",
                    details={"component": "redis"},
                    headers={"Retry-After": "5"},
                )
            result = self._hit_memory(key, limit, window)
        if not result.allowed:
            logger.warning("rate_limit_exceeded", extra={"stage": "http", "action": action, "key": key})
        return result

    def _hit_redis(self, key: str, limit: int, window: int) -> RateLimitResult | None:
        client = get_redis()
        if client is None:
            return None
        bucket = int(time.time()) // window
        redis_key = f"{key}:{bucket}"
        try:
            pipe = client.pipeline(transaction=True)  # MULTI ... EXEC: INCR+EXPIRE are atomic
            pipe.incr(redis_key)
            pipe.expire(redis_key, window)
            count = int(pipe.execute()[0])
        except (RedisError, OSError) as exc:
            logger.warning("redis_rate_limit_failed", extra={"error": str(exc)})
            mark_redis_failed()
            return None
        reset = window - (int(time.time()) % window)
        return RateLimitResult(count <= limit, limit, limit - count, reset)

    def _hit_memory(self, key: str, limit: int, window: int) -> RateLimitResult:
        bucket = int(time.time()) // window
        with self._lock:
            stored_bucket, count = self._memory[key]
            count = count + 1 if stored_bucket == bucket else 1
            self._memory[key] = (bucket, count)
        reset = window - (int(time.time()) % window)
        return RateLimitResult(count <= limit, limit, limit - count, reset)

    def reset(self) -> None:
        with self._lock:
            self._memory.clear()


_rate_limiter: RateLimiter | None = None


def get_rate_limiter() -> RateLimiter:
    global _rate_limiter
    if _rate_limiter is None:
        _rate_limiter = RateLimiter()
    return _rate_limiter


def reset_rate_limiter() -> None:
    global _rate_limiter
    _rate_limiter = None


def protect_endpoint(action: str) -> Callable[[Request, Response], None]:
    """FastAPI dependency: enforce the limit and expose X-RateLimit-* headers on success."""

    def _guard(request: Request, response: Response) -> None:
        result = get_rate_limiter().check(request, action)
        if result is None:
            return
        if not result.allowed:
            raise RateLimitExceededError(
                f"Rate limit exceeded for {action}. Please try again later.", headers=result.headers()
            )
        for name, value in result.headers().items():
            response.headers[name] = value

    return _guard
