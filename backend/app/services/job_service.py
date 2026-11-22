"""Job service: lifecycle, progress, cancellation for optimization jobs."""

import logging
import threading
import time
import uuid
from typing import Any

from app.core.config import get_settings
from app.core.constants import TERMINAL_JOB_STATUSES, JobStatus
from app.core.exceptions import NotFoundError
from app.repositories.jobs import JobRepository
from app.schemas.optimize_schema import OptimizeRequest
from app.utils.time_utils import utc_now_iso

logger = logging.getLogger(__name__)

# Fraction of one iteration completed when each stage *starts*.
STAGE_FRACTION = {
    JobStatus.GENERATING: 0.0,
    JobStatus.SAFETY_CHECKING: 0.25,
    JobStatus.SIMULATING: 0.45,
    JobStatus.SCORING: 0.65,
    JobStatus.CRITICIZING: 0.9,
}
_TERMINAL_VALUES = [status.value for status in TERMINAL_JOB_STATUSES]


class JobService:
    """Manages the optimization_jobs collection through JobRepository."""

    def __init__(self, repository: JobRepository | None = None) -> None:
        self.repo = repository or JobRepository()

    # -- create ----------------------------------------------------------------------
    def create_job(self, request: OptimizeRequest, user_id: str | None = None) -> dict:
        settings = get_settings()
        now = utc_now_iso()
        doc: dict[str, Any] = {
            "_id": str(uuid.uuid4()),
            "user_id": user_id,
            "status": JobStatus.QUEUED.value,
            "input": {
                "text": request.text,
                "brief": request.brief,
                "content_type": request.content_type,
                "tone": request.tone,
                "platform": request.platform,
                "brand_terms": request.brand_terms or [],
            },
            "config": {
                "max_iterations": request.max_iterations,
                "target_score": request.target_score,
                "convergence_threshold": request.convergence_threshold,
                "variant_count": request.variant_count,
            },
            "provider": settings.llm_provider,
            "model": settings.local_model if settings.llm_provider == "local" else None,
            "progress": {
                "iteration": 0,
                "total_iterations": request.max_iterations,
                "percent": 0.0,
                "stage": JobStatus.QUEUED.value,
            },
            "cancel_requested": False,
            "variants": [],
            "critic_directives": [],
            "iteration_history": [],
            "best_variant_id": None,
            "scores": None,
            "error_message": None,
            "created_at": now,
            "updated_at": now,
            "completed_at": None,
        }
        return self.repo.insert(doc)

    # -- read ------------------------------------------------------------------------
    def get_job(self, job_id: str) -> dict:
        return self.repo.get(job_id)

    def get_job_for_user(self, job_id: str, user_id: str | None) -> dict:
        return self.repo.get(job_id, user_id)

    def get_job_status(self, job_id: str, user_id: str | None = None) -> dict:
        doc = self.repo.get(job_id, user_id)
        progress = doc.get("progress") or {}
        done = doc["status"] == JobStatus.COMPLETED.value
        return {
            "job_id": doc["_id"],
            "status": doc["status"],
            "error": doc.get("error_message"),
            "iteration": progress.get("iteration", 0),
            "total_iterations": progress.get("total_iterations", 0),
            "percent": 100.0 if done else float(progress.get("percent", 0.0)),
            "stage": progress.get("stage"),
        }

    def get_job_result(self, job_id: str) -> dict:
        return self.get_job(job_id)

    # -- update ----------------------------------------------------------------------
    def update_job_status(self, job_id: str, status: JobStatus | str, error: str | None = None) -> None:
        """Set status. Terminal states are never overwritten by late stage updates."""
        value = status.value if isinstance(status, JobStatus) else status
        fields: dict = {"status": value, "progress.stage": value}
        if error is not None:
            fields["error_message"] = error
        if value == JobStatus.COMPLETED.value:
            fields["completed_at"] = utc_now_iso()
            fields["progress.percent"] = 100.0
        guard = None if value in _TERMINAL_VALUES else _TERMINAL_VALUES
        if not self.repo.update(job_id, fields, only_if_status_not=guard):
            if self.repo.find(job_id) is None:
                raise NotFoundError(f"Job {job_id} was not found")
            return  # job already terminal; ignore the late update
        logger.info("job_status_updated", extra={"job_id": job_id, "stage": "optimization", "status": value})

    def update_progress(
        self, job_id: str, *, iteration: int, total_iterations: int, percent: float, stage: str
    ) -> None:
        self.repo.update(
            job_id,
            {
                "status": stage,
                "progress": {
                    "iteration": iteration,
                    "total_iterations": total_iterations,
                    "percent": round(min(percent, 99.0), 1),
                    "stage": stage,
                },
            },
            only_if_status_not=_TERMINAL_VALUES,
        )

    def mark_failed(self, job_id: str, error: str) -> None:
        self.update_job_status(job_id, JobStatus.FAILED, error=error)

    # -- cancellation ----------------------------------------------------------------
    def request_cancel(self, job_id: str, user_id: str | None) -> dict:
        doc = self.repo.get(job_id, user_id)
        if doc["status"] in _TERMINAL_VALUES:
            return doc
        self.repo.request_cancel(job_id)
        if doc["status"] == JobStatus.QUEUED.value:
            self.update_job_status(job_id, JobStatus.CANCELLED)
        return self.repo.get(job_id)

    def is_cancel_requested(self, job_id: str) -> bool:
        return self.repo.is_cancel_requested(job_id)


class ProgressTracker:
    """Translates pipeline stage events into throttled, per-iteration progress writes."""

    def __init__(self, jobs: JobService, job_id: str, total_iterations: int) -> None:
        self.jobs = jobs
        self.job_id = job_id
        self.total = max(1, total_iterations)
        self.interval = get_settings().progress_write_interval_seconds
        self._last_write = 0.0
        self._last_stage: str | None = None
        self._lock = threading.Lock()

    def on_stage(self, status: JobStatus, iteration: int) -> None:
        """Called per variant x stage; writes at most once per interval unless the iteration ticks."""
        now = time.monotonic()
        with self._lock:
            new_iteration_start = status == JobStatus.GENERATING
            if not new_iteration_start and now - self._last_write < self.interval:
                return
            self._last_write = now
            self._last_stage = status.value
        fraction = STAGE_FRACTION.get(status, 0.0)
        percent = (iteration + fraction) / self.total * 100
        self.jobs.update_progress(
            self.job_id,
            iteration=iteration + 1,
            total_iterations=self.total,
            percent=percent,
            stage=status.value,
        )

    def on_iteration_complete(self, iteration: int) -> None:
        self.jobs.update_progress(
            self.job_id,
            iteration=iteration + 1,
            total_iterations=self.total,
            percent=(iteration + 1) / self.total * 100,
            stage=self._last_stage or JobStatus.OPTIMIZING.value,
        )
