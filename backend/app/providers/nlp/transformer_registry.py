"""Process-wide lazy singletons for transformer pipelines (loaded once, never per request)."""

import importlib.util
import logging
import threading
from typing import Any

from app.core.config import get_settings

logger = logging.getLogger(__name__)

_lock = threading.Lock()
_pipelines: dict[tuple[str, str], Any] = {}
_failed: set[tuple[str, str]] = set()


def transformers_available() -> bool:
    return importlib.util.find_spec("transformers") is not None


def transformers_enabled() -> bool:
    """ENABLE_TRANSFORMERS: true/false force the choice; unset = auto-detect the optional install."""
    setting = get_settings().enable_transformers
    if setting is None:
        return transformers_available()
    return setting and transformers_available()


def get_pipeline(task: str, model: str, **kwargs: Any) -> Any | None:
    """Return the shared pipeline for (task, model), or None if unavailable (heuristic fallback)."""
    if not model or not transformers_enabled():
        return None
    key = (task, model)
    if key in _pipelines:
        return _pipelines[key]
    if key in _failed:
        return None
    with _lock:
        if key in _pipelines:
            return _pipelines[key]
        if key in _failed:
            return None
        try:
            from transformers import pipeline  # imported lazily: optional dependency

            logger.info("transformer_loading", extra={"task": task, "model": model})
            _pipelines[key] = pipeline(task, model=model, **kwargs)  # type: ignore[call-overload]
        except Exception as exc:
            logger.warning("transformer_load_failed_using_heuristics", extra={"model": model, "error": str(exc)})
            _failed.add(key)
            return None
        return _pipelines[key]


def reset_registry() -> None:
    """Forget loaded pipelines (tests)."""
    with _lock:
        _pipelines.clear()
        _failed.clear()
