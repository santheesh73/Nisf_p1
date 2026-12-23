"""Per-job accounting of LLM calls (tokens, latency, cost), safe to use from parallel calls."""

import threading
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import asdict, dataclass
from typing import Any

from app.core.config import get_settings

TOKENS_PER_PRICE_UNIT = 1_000_000


@dataclass(frozen=True)
class LLMCall:
    purpose: str  # generate | judge | compare | critic | moderate
    provider: str
    model: str
    ok: bool
    latency_ms: float
    prompt_tokens: int | None = None  # None = the provider did not report usage
    completion_tokens: int | None = None

    @property
    def cost_usd(self) -> float | None:
        """Cost from LLM_PRICES, or None when the price or token counts are unknown (never guessed)."""
        price = get_settings().llm_prices.get(self.model)
        if price is None or self.prompt_tokens is None or self.completion_tokens is None:
            return None
        return (self.prompt_tokens * price["input"] + self.completion_tokens * price["output"]) / TOKENS_PER_PRICE_UNIT


class UsageRecorder:
    def __init__(self) -> None:
        self._calls: list[LLMCall] = []
        self._lock = threading.Lock()

    def add(self, call: LLMCall) -> None:
        with self._lock:
            self._calls.append(call)

    @property
    def calls(self) -> list[LLMCall]:
        with self._lock:
            return list(self._calls)

    def summary(self) -> dict[str, Any]:
        calls = self.calls
        purposes = sorted({call.purpose for call in calls})
        return {
            **_totals(calls),
            "by_purpose": {name: _totals([c for c in calls if c.purpose == name]) for name in purposes},
            "models": sorted({f"{call.provider}/{call.model}" for call in calls}),
        }

    def as_dicts(self) -> list[dict[str, Any]]:
        return [asdict(call) for call in self.calls]


def _totals(calls: list[LLMCall]) -> dict[str, Any]:
    succeeded = [call for call in calls if call.ok]
    costs = [call.cost_usd for call in succeeded]
    known = [cost for cost in costs if cost is not None]
    return {
        "calls": len(calls),
        "failed_calls": len(calls) - len(succeeded),
        "prompt_tokens": sum(call.prompt_tokens or 0 for call in calls),
        "completion_tokens": sum(call.completion_tokens or 0 for call in calls),
        # A partial sum would understate the bill, so any unknown price makes the total unknown.
        "cost_usd": round(sum(known), 6) if len(known) == len(costs) else None,
        "llm_time_ms": round(sum(call.latency_ms for call in calls), 1),
    }


_recorder: ContextVar[UsageRecorder | None] = ContextVar("llm_usage_recorder", default=None)


@contextmanager
def track_usage() -> Iterator[UsageRecorder]:
    recorder = UsageRecorder()
    token = _recorder.set(recorder)
    try:
        yield recorder
    finally:
        _recorder.reset(token)


def record_call(call: LLMCall) -> None:
    recorder = _recorder.get()
    if recorder is not None:
        recorder.add(call)
