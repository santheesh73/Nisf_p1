from typing import Any, Literal

from pydantic import BaseModel, Field

from app.schemas.critic_schema import CriticDirectiveSchema
from app.schemas.score_schema import ScoreBreakdown
from app.schemas.variant_schema import VariantOut


class JobStatusResponse(BaseModel):
    job_id: str
    status: str
    error: str | None = None
    iteration: int = 0
    total_iterations: int = 0
    percent: float = 0.0
    stage: str | None = None


class JobCancelResponse(BaseModel):
    job_id: str
    status: str
    cancel_requested: bool = True


class IterationHistoryItem(BaseModel):
    iteration: int
    best_score: float
    improvement: float
    selected_variant: str | None = None
    stop_reason: str | None = None


class ComparisonResult(BaseModel):
    """Head-to-head result of the returned copy against the user's original."""

    outcome: Literal["improved", "kept_original", "no_original"]
    engine: Literal["llm", "heuristic"] | None = None
    reason: str | None = None
    original_score: float | None = None
    best_score: float | None = None
    judge_independent: bool = False  # True when a different model judged than wrote


class JobResultResponse(BaseModel):
    job_id: str
    status: str
    best_variant: VariantOut | None
    variants: list[VariantOut]
    scores: ScoreBreakdown | None = None
    critic_directives: list[CriticDirectiveSchema] = Field(default_factory=list)
    iteration_history: list[dict]
    error: str | None = None
    provider: str | None = None  # provider that actually produced the variants
    original: VariantOut | None = None  # the user's own copy, scored like every variant
    comparison: ComparisonResult | None = None
    llm_usage: dict[str, Any] | None = None
    notices: list[str] = Field(default_factory=list)
