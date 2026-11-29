import logging
from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Depends, Header, Response, status
from kombu.exceptions import KombuError

from app.core.auth import CurrentUser, get_current_user
from app.core.constants import JobStatus
from app.core.exceptions import ServiceUnavailableError
from app.core.rate_limit import protect_endpoint
from app.providers.llm import get_llm_provider
from app.schemas.optimize_schema import OptimizeRequest, OptimizeResponse
from app.services.generation.generation_service import ensure_language_supported
from app.services.idempotency_service import IdempotencyService
from app.services.job_dispatcher import choose_executor, dispatch_job
from app.services.job_service import JobService

router = APIRouter(prefix="/optimize", tags=["optimize"])
logger = logging.getLogger(__name__)


@router.post(
    "",
    response_model=OptimizeResponse,
    status_code=status.HTTP_202_ACCEPTED,
    dependencies=[Depends(protect_endpoint("optimize"))],
)
def create_optimization_job(
    payload: OptimizeRequest,
    background_tasks: BackgroundTasks,
    response: Response,
    current_user: Annotated[CurrentUser, Depends(get_current_user)],
    idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key")] = None,
) -> OptimizeResponse:
    """Enqueue an optimization and return ``202`` with a ``job_id`` immediately."""
    ensure_language_supported(get_llm_provider().name, payload.text, payload.brief)  # fail fast, before any job exists
    user_id = None if current_user.is_dev else current_user.id

    def _create() -> dict:
        executor = choose_executor()  # 503 *before* a job exists if production has no broker
        job_doc = JobService().create_job(payload, user_id=user_id)
        job_id = job_doc["_id"]
        try:
            dispatch_job(job_id, executor, background_tasks)
        except (KombuError, OSError) as exc:
            JobService().mark_failed(job_id, "Could not enqueue the job.")
            logger.error("job_enqueue_failed", extra={"job_id": job_id, "error": str(exc)})
            raise ServiceUnavailableError("The job queue is unavailable right now. Please retry shortly.") from exc
        return {"job_id": job_id, "status": JobStatus.QUEUED.value}

    if idempotency_key:
        body, replayed = IdempotencyService().run(user_id, "optimize", idempotency_key, payload.model_dump(), _create)
        if replayed:
            response.headers["Idempotent-Replayed"] = "true"
    else:
        body = _create()
    return OptimizeResponse(**body)
