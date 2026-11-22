"""Decides where an optimization job runs: Celery worker (preferred) or in-process (local mode)."""

import logging
import time

from fastapi import BackgroundTasks
from kombu.exceptions import KombuError

from app.core.config import get_settings
from app.core.context import get_request_id
from app.core.exceptions import ServiceUnavailableError

logger = logging.getLogger(__name__)

_BROKER_CACHE_SECONDS = 3.0
_broker_state: tuple[float, bool] = (0.0, False)


def broker_available() -> bool:
    """Fast (<~0.5s) broker probe, cached for a few seconds so a dead broker never slows requests."""
    global _broker_state
    checked_at, state = _broker_state
    if time.monotonic() - checked_at < _BROKER_CACHE_SECONDS:
        return state
    from app.workers.celery_app import celery_app

    try:
        with celery_app.connection_for_write() as connection:
            connection.ensure_connection(max_retries=0, timeout=0.5)
        state = True
    except (KombuError, OSError):
        state = False
    _broker_state = (time.monotonic(), state)
    return state


def reset_broker_cache() -> None:
    global _broker_state
    _broker_state = (0.0, False)


def choose_executor() -> str:
    """Return "celery" or "inprocess", or raise 503 when production has no broker."""
    settings = get_settings()
    mode = settings.job_execution_mode
    if mode == "inprocess":
        if settings.is_production:
            logger.warning("inprocess_execution_in_production")
        return "inprocess"
    if broker_available():
        return "celery"
    if mode == "celery" or settings.is_production:
        raise ServiceUnavailableError(
            "The job queue is unavailable right now. Please retry shortly.", details={"component": "celery"}
        )
    logger.warning("celery_broker_unavailable_using_inprocess_executor", extra={"stage": "optimization"})
    return "inprocess"


def dispatch_job(job_id: str, executor: str, background_tasks: BackgroundTasks) -> None:
    from app.workers.optimization_tasks import execute_text_optimization, run_text_optimization

    request_id = get_request_id()
    if executor == "celery":
        run_text_optimization.apply_async(args=[job_id, request_id])
    else:
        background_tasks.add_task(execute_text_optimization, job_id, request_id)
