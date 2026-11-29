from app.core.config import get_settings
from app.schemas.score_schema import DimensionDetail, ScoreBreakdown
from app.utils.score_utils import weighted_attention


class CompositeScorer:
    def score(
        self,
        dimensions: dict[str, float],
        *,
        details: dict[str, DimensionDetail] | None = None,
        engine: str = "heuristic",
        judge_model: str | None = None,
        warnings: list[str] | None = None,
    ) -> ScoreBreakdown:
        payload = dict(dimensions)
        payload["attention_coefficient"] = weighted_attention(payload, get_settings().score_weights)
        return ScoreBreakdown(
            **payload, details=details or {}, engine=engine, judge_model=judge_model, warnings=warnings or []
        )
