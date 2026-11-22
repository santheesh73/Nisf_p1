"""Shared, lazily-created Redis client with a short negative cache when Redis is down."""

import logging
import time

from redis import Redis
from redis.exceptions import RedisError

from app.core.config import get_settings

logger = logging.getLogger(__name__)

_client: Redis | None = None
_down_until = 0.0
_RETRY_AFTER_SECONDS = 5.0


def get_redis() -> Redis | None:
    """Return a connected Redis client, or None if unavailable (re-probed every few seconds)."""
    global _client, _down_until
    if _client is not None:
        return _client
    if time.monotonic() < _down_until:
        return None
    try:
        candidate = Redis.from_url(
            get_settings().redis_url, socket_timeout=1, socket_connect_timeout=0.3, decode_responses=True
        )
        candidate.ping()
    except (RedisError, OSError) as exc:
        logger.info("redis_unavailable", extra={"error": str(exc)})
        _down_until = time.monotonic() + _RETRY_AFTER_SECONDS
        return None
    _client = candidate
    return _client


def override_redis(client: Redis | None) -> None:
    """Inject a client (tests use fakeredis) and reset the negative cache."""
    global _client, _down_until
    _client = client
    _down_until = 0.0


def reset_redis() -> None:
    override_redis(None)


def mark_redis_failed() -> None:
    """Drop a client that just errored so the next call re-probes."""
    global _client, _down_until
    _client = None
    _down_until = time.monotonic() + _RETRY_AFTER_SECONDS
