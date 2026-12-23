from fastapi import APIRouter, Depends

from app.core.auth import CurrentUser, get_current_user
from app.core.exceptions import InvalidFeedbackError
from app.core.rate_limit import protect_endpoint
from app.schemas.feedback_schema import FeedbackMetricIn, FeedbackMetricOut
from app.services.feedback_service import FeedbackService
from app.services.job_service import JobService

router = APIRouter(prefix="/feedback", tags=["feedback"])


@router.post("", response_model=FeedbackMetricOut, dependencies=[Depends(protect_endpoint("feedback"))])
def record_feedback(
    payload: FeedbackMetricIn,
    current_user: CurrentUser = Depends(get_current_user),
) -> FeedbackMetricOut:
    user_id = None if current_user.is_dev else current_user.id
    if payload.impressions and payload.clicks > payload.impressions:
        raise InvalidFeedbackError("Clicks cannot be higher than impressions.")
    if payload.variant_id and not payload.job_id:
        raise InvalidFeedbackError("A variant needs the job it belongs to.")
    if payload.job_id:
        job = JobService().get_job_for_user(payload.job_id, user_id)
        known = {variant.get("id") for variant in [*(job.get("variants") or []), job.get("original") or {}]}
        if payload.variant_id and payload.variant_id not in known:
            raise InvalidFeedbackError(f"This job has no variant '{payload.variant_id}'.")
    return FeedbackService().record(payload, user_id=user_id)
