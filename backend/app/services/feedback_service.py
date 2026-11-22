"""Feedback service: stores performance feedback metrics."""

import uuid

from app.repositories.feedback import FeedbackRepository
from app.schemas.feedback_schema import FeedbackMetricIn, FeedbackMetricOut
from app.utils.time_utils import utc_now_iso


class FeedbackService:
    def __init__(self, repository: FeedbackRepository | None = None) -> None:
        self.repo = repository or FeedbackRepository()

    def record(self, payload: FeedbackMetricIn, user_id: str | None = None) -> FeedbackMetricOut:
        impressions = payload.impressions
        ctr = payload.ctr if payload.ctr is not None else (payload.clicks / impressions if impressions else 0.0)
        conversion_rate = (
            payload.conversion_rate
            if payload.conversion_rate is not None
            else (payload.conversions / impressions if impressions else 0.0)
        )
        doc = {
            "_id": str(uuid.uuid4()),
            "user_id": user_id,
            **payload.model_dump(exclude={"ctr", "conversion_rate"}),
            "ctr": ctr,
            "conversion_rate": conversion_rate,
            "created_at": utc_now_iso(),
        }
        self.repo.insert(doc)
        return FeedbackMetricOut(
            id=doc["_id"],
            user_id=user_id,
            **payload.model_dump(exclude={"ctr", "conversion_rate"}),
            ctr=ctr,
            conversion_rate=conversion_rate,
        )
