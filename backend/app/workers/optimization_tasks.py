"""Optimization job runner, shared by the Celery worker and the in-process (local) executor."""

import logging
import time
from typing import Any

from app.core.config import get_settings
from app.core.constants import TERMINAL_JOB_STATUSES, JobStatus
from app.core.context import job_id_var, request_id_var
from app.core.exceptions import JobCancelledError, JobTimeoutError
from app.core.llm_usage import track_usage
from app.pipelines.text import TextPipeline
from app.schemas.optimize_schema import OptimizeRequest
from app.services.job_service import JobService, ProgressTracker
from app.services.optimization import OptimizeHooks
from app.services.result_service import ResultService
from app.workers.celery_app import celery_app

logger = logging.getLogger(__name__)

GENERIC_FAILURE_MESSAGE = "The optimization failed unexpectedly. Please try again."


@celery_app.task(bind=True, name="optimization.run_text_optimization")
def run_text_optimization(self: Any, job_id: str, request_id: str | None = None) -> dict:
    return execute_text_optimization(job_id, request_id)


def _build_request(job_doc: dict) -> OptimizeRequest:
    inp, cfg = job_doc["input"], job_doc["config"]
    return OptimizeRequest(
        text=inp.get("text"),
        brief=inp.get("brief"),
        content_type=inp.get("content_type", "marketing"),
        tone=inp.get("tone", "clear"),
        platform=inp.get("platform", "web"),
        max_iterations=cfg.get("max_iterations", 3),
        target_score=cfg.get("target_score", 85.0),
        convergence_threshold=cfg.get("convergence_threshold", 2.0),
        variant_count=cfg.get("variant_count", 4),
        brand_terms=inp.get("brand_terms", []),
    )


def execute_text_optimization(job_id: str, request_id: str | None = None) -> dict:
    """Run the full pipeline for a job and persist the outcome. Never raises for job-level failures."""
    settings = get_settings()
    jobs = JobService()
    results = ResultService()
    job_token = job_id_var.set(job_id)
    request_token = request_id_var.set(request_id) if request_id else None
    started = time.perf_counter()
    try:
        job_doc = jobs.get_job(job_id)
        if job_doc["status"] in {status.value for status in TERMINAL_JOB_STATUSES}:
            return {"job_id": job_id, "status": job_doc["status"]}  # e.g. cancelled while queued
        request = _build_request(job_doc)
        jobs.update_job_status(job_id, JobStatus.RUNNING)

        tracker = ProgressTracker(jobs, job_id, request.max_iterations)
        hooks = OptimizeHooks(
            on_stage=tracker.on_stage,
            on_iteration_complete=tracker.on_iteration_complete,
            should_cancel=lambda: jobs.is_cancel_requested(job_id),
            deadline=time.monotonic() + settings.job_timeout_seconds,
            timeout_seconds=settings.job_timeout_seconds,
        )
        with track_usage() as usage:
            try:
                result = TextPipeline().optimize(request, hooks=hooks)
            finally:
                jobs.save_llm_usage(job_id, usage.summary())  # failed and cancelled jobs cost money too
        results.persist_result(job_id, result)
        jobs.update_job_status(job_id, JobStatus.COMPLETED)
        logger.info(
            "optimization_completed",
            extra={"stage": "optimization", "duration_ms": round((time.perf_counter() - started) * 1000, 2)},
        )
        return {"job_id": job_id, "status": JobStatus.COMPLETED.value}
    except JobCancelledError:
        jobs.update_job_status(job_id, JobStatus.CANCELLED)
        logger.info("optimization_cancelled", extra={"stage": "optimization"})
        return {"job_id": job_id, "status": JobStatus.CANCELLED.value}
    except JobTimeoutError as exc:
        jobs.mark_failed(job_id, exc.message)
        logger.warning("optimization_timeout", extra={"stage": "optimization"})
        return {"job_id": job_id, "status": JobStatus.FAILED.value}
    except Exception as exc:
        logger.exception("optimization_failed", extra={"stage": "optimization"})
        message = (
            f"{GENERIC_FAILURE_MESSAGE} ({type(exc).__name__}: {exc})" if settings.debug else GENERIC_FAILURE_MESSAGE
        )
        try:
            jobs.mark_failed(job_id, message)
        except Exception:
            logger.exception("optimization_mark_failed_error")
        return {"job_id": job_id, "status": JobStatus.FAILED.value}
    finally:
        job_id_var.reset(job_token)
        if request_token is not None:
            request_id_var.reset(request_token)
