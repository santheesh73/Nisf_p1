"""Bounded thread-pool map that keeps contextvars (request/job id, usage recorder) in each call."""

from collections.abc import Callable, Sequence
from concurrent.futures import ThreadPoolExecutor
from contextvars import copy_context
from typing import TypeVar

from app.core.config import get_settings

T = TypeVar("T")
R = TypeVar("R")


def parallel_map(function: Callable[[T], R], items: Sequence[T]) -> list[R]:
    """Like ``[function(item) for item in items]`` with up to LLM_MAX_PARALLEL_CALLS in flight."""
    workers = min(len(items), get_settings().llm_max_parallel_calls)
    if workers <= 1:
        return [function(item) for item in items]
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = [pool.submit(copy_context().run, function, item) for item in items]
        return [future.result() for future in futures]
