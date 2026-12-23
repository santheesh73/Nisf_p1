from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.core.constants import MAX_BRAND_TERM_CHARS, MAX_BRAND_TERMS, MAX_LABEL_CHARS, MAX_TEXT_CHARS
from app.schemas.simulation_schema import SimulationResultSchema

ScoreEngine = Literal["hybrid", "heuristic"]


class ScoreRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    text: str = Field(min_length=1, max_length=MAX_TEXT_CHARS)
    content_type: str = Field(default="marketing", max_length=MAX_LABEL_CHARS)
    tone: str = Field(default="clear", max_length=MAX_LABEL_CHARS)
    platform: str = Field(default="web", max_length=MAX_LABEL_CHARS)
    brand_terms: list[str] = Field(default_factory=list, max_length=MAX_BRAND_TERMS)


class DimensionDetail(BaseModel):
    """How one dimension score was produced, so the UI can explain it."""

    score: float
    heuristic_score: float
    judge_score: float | None = None
    engine: ScoreEngine = "heuristic"
    rationale: str | None = None
    evidence: str | None = None


class ScoreBreakdown(BaseModel):
    clarity: float
    engagement: float
    emotional_resonance: float
    readability: float
    originality: float
    brand_fit: float
    safety: float
    attention_coefficient: float
    engine: ScoreEngine = "heuristic"  # "hybrid" = LLM judge blended with heuristics
    judge_model: str | None = None
    details: dict[str, DimensionDetail] = Field(default_factory=dict)
    warnings: list[str] = Field(default_factory=list)


class SafetyStatus(BaseModel):
    safe: bool
    flags: list[str] = Field(default_factory=list)


class ScoreResponse(ScoreBreakdown):
    """Scores plus the signals behind them, so clients never have to guess at safety or sentiment."""

    simulation: SimulationResultSchema
    safety_check: SafetyStatus


__all__ = [
    "MAX_BRAND_TERM_CHARS",
    "DimensionDetail",
    "SafetyStatus",
    "ScoreBreakdown",
    "ScoreEngine",
    "ScoreRequest",
    "ScoreResponse",
]
