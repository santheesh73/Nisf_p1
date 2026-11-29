from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.core.constants import (
    DEFAULT_CONVERGENCE_THRESHOLD,
    DEFAULT_ITERATIONS,
    DEFAULT_TARGET_SCORE,
    DEFAULT_VARIANTS,
    MAX_BRAND_TERM_CHARS,
    MAX_BRAND_TERMS,
    MAX_ITERATIONS,
    MAX_LABEL_CHARS,
    MAX_TEXT_CHARS,
    MAX_VARIANTS,
    MIN_ITERATIONS,
    MIN_VARIANTS,
)
from app.schemas.text_input import normalize_optional_text, reject_placeholder


def clean_brand_terms(terms: list[str]) -> list[str]:
    cleaned: list[str] = []
    for term in terms:
        value = " ".join(str(term).split())
        if not value:
            continue
        if len(value) > MAX_BRAND_TERM_CHARS:
            raise ValueError(f"Brand terms must be at most {MAX_BRAND_TERM_CHARS} characters.")
        if value.lower() not in {existing.lower() for existing in cleaned}:
            cleaned.append(value)
    return cleaned


class OptimizeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    text: str | None = Field(default=None, max_length=MAX_TEXT_CHARS)
    brief: str | None = Field(default=None, max_length=MAX_TEXT_CHARS)
    content_type: str = Field(default="marketing", max_length=MAX_LABEL_CHARS)
    tone: str = Field(default="clear", max_length=MAX_LABEL_CHARS)
    platform: str = Field(default="web", max_length=MAX_LABEL_CHARS)
    max_iterations: int = Field(default=DEFAULT_ITERATIONS, ge=MIN_ITERATIONS, le=MAX_ITERATIONS)
    target_score: float = Field(default=DEFAULT_TARGET_SCORE, ge=0, le=100)
    convergence_threshold: float = Field(default=DEFAULT_CONVERGENCE_THRESHOLD, ge=0, le=100)
    variant_count: int = Field(default=DEFAULT_VARIANTS, ge=MIN_VARIANTS, le=MAX_VARIANTS)
    brand_terms: list[str] = Field(default_factory=list, max_length=MAX_BRAND_TERMS)

    @field_validator("brand_terms")
    @classmethod
    def _clean_terms(cls, value: list[str]) -> list[str]:
        return clean_brand_terms(value)

    @model_validator(mode="after")
    def require_text_or_brief(self) -> "OptimizeRequest":
        self.text = normalize_optional_text(self.text)
        self.brief = normalize_optional_text(self.brief)
        if not (self.text or self.brief):
            raise ValueError("Either text or brief is required")
        reject_placeholder(self.text, "text")
        reject_placeholder(self.brief, "brief")
        return self


class OptimizeResponse(BaseModel):
    job_id: str
    status: str
