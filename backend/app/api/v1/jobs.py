from typing import Annotated

from fastapi import APIRouter, Depends

from app.core.auth import CurrentUser, get_current_user
from app.schemas.job_schema import JobCancelResponse, JobResultResponse, JobStatusResponse
from app.services.job_service import JobService
from app.services.result_service import ResultService

router = APIRouter(prefix="/jobs", tags=["jobs"])

CurrentUserDep = Annotated[CurrentUser, Depends(get_current_user)]


def _owner(current_user: CurrentUser) -> str | None:
    return None if current_user.is_dev else current_user.id


@router.get("/{job_id}/status", response_model=JobStatusResponse)
def get_job_status(job_id: str, current_user: CurrentUserDep) -> JobStatusResponse:
    return JobStatusResponse(**JobService().get_job_status(job_id, user_id=_owner(current_user)))


@router.get("/{job_id}/result", response_model=JobResultResponse)
def get_job_result(job_id: str, current_user: CurrentUserDep) -> JobResultResponse:
    job_doc = JobService().get_job_for_user(job_id, user_id=_owner(current_user))
    return ResultService().build_job_result(job_doc)


@router.post("/{job_id}/cancel", response_model=JobCancelResponse)
def cancel_job(job_id: str, current_user: CurrentUserDep) -> JobCancelResponse:
    """Request cancellation. Running jobs stop at the next checkpoint; queued jobs cancel immediately."""
    doc = JobService().request_cancel(job_id, user_id=_owner(current_user))
    return JobCancelResponse(
        job_id=job_id, status=doc["status"], cancel_requested=bool(doc.get("cancel_requested"))
    )
