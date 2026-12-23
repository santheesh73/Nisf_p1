from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.core.constants import (
    GENERATE_MAX_VARIANTS,
    GENERATE_MIN_VARIANTS,
    MAX_BRAND_TERMS,
    MAX_LABEL_CHARS,
    MAX_TEXT_CHARS,
)
from app.schemas.fact_schema import FactCheckResult
from app.schemas.optimize_schema import clean_brand_terms
from app.schemas.text_input import normalize_optional_text, reject_placeholder


class GenerateTextRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    text: str | None = Field(default=None, max_length=MAX_TEXT_CHARS)
    brief: str | None = Field(default=None, max_length=MAX_TEXT_CHARS)
    content_type: str = Field(default="marketing", max_length=MAX_LABEL_CHARS)
    tone: str = Field(default="clear", max_length=MAX_LABEL_CHARS)
    platform: str = Field(default="web", max_length=MAX_LABEL_CHARS)
    variant_count: int = Field(default=3, ge=GENERATE_MIN_VARIANTS, le=GENERATE_MAX_VARIANTS)
    brand_terms: list[str] = Field(default_factory=list, max_length=MAX_BRAND_TERMS)

    @field_validator("brand_terms")
    @classmethod
    def _clean_terms(cls, value: list[str]) -> list[str]:
        return clean_brand_terms(value)

    @model_validator(mode="after")
    def require_text_or_brief(self) -> "GenerateTextRequest":
        self.text = normalize_optional_text(self.text)
        self.brief = normalize_optional_text(self.brief)
        if not (self.text or self.brief):
            raise ValueError("Either text or brief is required")
        reject_placeholder(self.text, "text")
        reject_placeholder(self.brief, "brief")
        return self


class GenerateVariant(BaseModel):
    id: str
    text: str
    metadata: dict[str, str]
    fact_check: FactCheckResult | None = None


class GenerateTextResponse(BaseModel):
    provider: str
    model: str
    variant_count: int
    variants: list[GenerateVariant]
    notices: list[str] = Field(default_factory=list)
