"""Small JSON cache: Redis when available, bounded in-process LRU otherwise."""

import json
import threading
import time
from collections import OrderedDict
from typing import Any, cast

from redis.exceptions import RedisError

from app.core.redis_client import get_redis, mark_redis_failed

_MEMORY_MAX_ENTRIES = 512


class JsonCache:
    def __init__(self) -> None:
        self._memory: OrderedDict[str, tuple[float, str]] = OrderedDict()
        self._lock = threading.Lock()

    def get(self, key: str) -> Any | None:
        client = get_redis()
        if client is not None:
            try:
                raw = client.get(key)
                return json.loads(cast(str, raw)) if raw else None
            except (RedisError, OSError):
                mark_redis_failed()
        with self._lock:
            entry = self._memory.get(key)
            if entry is None:
                return None
            expires_at, raw = entry
            if expires_at < time.monotonic():
                self._memory.pop(key, None)
                return None
            self._memory.move_to_end(key)
            return json.loads(raw)

    def set(self, key: str, value: Any, ttl_seconds: int) -> None:
        if ttl_seconds <= 0:
            return
        raw = json.dumps(value)
        client = get_redis()
        if client is not None:
            try:
                client.set(key, raw, ex=ttl_seconds)
                return
            except (RedisError, OSError):
                mark_redis_failed()
        with self._lock:
            self._memory[key] = (time.monotonic() + ttl_seconds, raw)
            self._memory.move_to_end(key)
            while len(self._memory) > _MEMORY_MAX_ENTRIES:
                self._memory.popitem(last=False)

    def clear_memory(self) -> None:
        with self._lock:
            self._memory.clear()


cache = JsonCache()
