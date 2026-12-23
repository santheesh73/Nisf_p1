"""Space out LLM calls so parallel jobs stay under a provider's requests-per-minute limit."""

import threading
import time

_lock = threading.Lock()
_next_slot: dict[str, float] = {}


def wait_for_slot(key: str, requests_per_minute: int) -> float:
    """Block until this process may call ``key`` again; returns the seconds waited. 0 rpm = unlimited."""
    if requests_per_minute <= 0:
        return 0.0
    with _lock:
        now = time.monotonic()
        slot = max(now, _next_slot.get(key, 0.0))
        _next_slot[key] = slot + 60.0 / requests_per_minute
    delay = slot - now
    if delay > 0:
        time.sleep(delay)
    return delay
