"""LLM-as-judge scorer: one JSON call per variant, schema-validated, cached, with safe fallback."""

import json
import logging
import re
import threading
import time

from pydantic import BaseModel, Field, ValidationError, field_validator

from app.core.cache import cache
from app.core.config import get_settings
from app.core.constants import SCORE_DIMENSIONS
from app.core.prompting import wrap_data
from app.providers.llm.base_llm_provider import BaseLLMProvider
from app.services.scoring.rubric import build_judge_system_prompt
from app.utils.hash_utils import stable_hash

logger = logging.getLogger(__name__)

BREAKER_FAILURE_THRESHOLD = 3
BREAKER_COOLDOWN_SECONDS = 30.0
MAX_JUDGE_TOKENS = 900


class DimensionJudgement(BaseModel):
    score: float = Field(ge=0, le=100)
    rationale: str = Field(min_length=1, max_length=500)
    evidence: str = Field(default="", max_length=400)


class JudgeOutput(BaseModel):
    dimensions: dict[str, DimensionJudgement]

    @field_validator("dimensions")
    @classmethod
    def _all_dimensions(cls, value: dict[str, DimensionJudgement]) -> dict[str, DimensionJudgement]:
        missing = [name for name in SCORE_DIMENSIONS if name not in value]
        if missing:
            raise ValueError(f"missing dimensions: {missing}")
        return {name: value[name] for name in SCORE_DIMENSIONS}


class JudgeResult(BaseModel):
    dimensions: dict[str, DimensionJudgement]
    model: str
    cached: bool = False


class LLMJudgeScorer:
    """Scores copy against the anchored rubric. ``judge`` returns None whenever the LLM can't be used."""

    def __init__(self, provider: BaseLLMProvider) -> None:
        self.provider = provider
        self._failures = 0
        self._open_until = 0.0
        self._lock = threading.Lock()

    @property
    def available(self) -> bool:
        return self.provider.supports_json_completion and time.monotonic() >= self._open_until

    def cache_key(self, text: str, content_type: str, tone: str, platform: str, brand_terms: list[str] | None) -> str:
        settings = get_settings()
        params = json.dumps(
            [content_type, tone, platform, sorted(t.lower() for t in brand_terms or []), self.provider.model],
            ensure_ascii=False,
        )
        digest = stable_hash(f"{text}\x1f{params}\x1f{settings.judge_rubric_version}")
        return f"nisf:judge:{settings.judge_rubric_version}:{digest}"

    def judge(
        self,
        text: str,
        content_type: str = "marketing",
        tone: str = "clear",
        platform: str = "web",
        brand_terms: list[str] | None = None,
    ) -> JudgeResult | None:
        if not self.available:
            return None
        settings = get_settings()
        key = self.cache_key(text, content_type, tone, platform, brand_terms)
        cached = cache.get(key)
        if cached:
            try:
                return JudgeResult(
                    dimensions=JudgeOutput.model_validate(cached).dimensions, model=self.provider.model, cached=True
                )
            except ValidationError:
                logger.warning("judge_cache_entry_invalid", extra={"key": key})

        system = build_judge_system_prompt(content_type, tone, platform)
        user = (
            f"Copy to judge:\n{wrap_data('copy', text)}\n\n"
            f"Brand terms:\n{wrap_data('brand_terms', ', '.join(brand_terms or []) or 'none')}"
        )
        output: JudgeOutput | None = None
        for attempt in range(2):  # one retry, and only for malformed JSON
            try:
                raw = self.provider.complete_json(system, user, max_tokens=MAX_JUDGE_TOKENS)
            except Exception as exc:  # network/timeout/auth: don't retry, trip the breaker
                self._record_failure(exc)
                return None
            output = self._parse(raw, text)
            if output is not None:
                break
            logger.info("judge_invalid_json", extra={"attempt": attempt + 1})
        if output is None:
            self._record_failure(ValueError("invalid judge JSON after retry"))
            return None

        self._record_success()
        cache.set(key, output.model_dump(), settings.judge_cache_ttl_seconds)
        return JudgeResult(dimensions=output.dimensions, model=self.provider.model)

    # -- helpers -----------------------------------------------------------------------
    @staticmethod
    def _parse(raw: str | None, text: str) -> JudgeOutput | None:
        if not raw:
            return None
        match = re.search(r"\{[\s\S]*\}", raw)
        if not match:
            return None
        try:
            output = JudgeOutput.model_validate(json.loads(match.group(0)))
        except (ValidationError, json.JSONDecodeError):
            return None
        lowered = text.lower()
        for judgement in output.dimensions.values():
            # Drop evidence that is not actually in the copy (hallucinated quotes).
            if judgement.evidence and judgement.evidence.lower().strip(" .\"'") not in lowered:
                judgement.evidence = ""
        return output

    def _record_failure(self, exc: Exception) -> None:
        with self._lock:
            self._failures += 1
            if self._failures >= BREAKER_FAILURE_THRESHOLD:
                self._open_until = time.monotonic() + BREAKER_COOLDOWN_SECONDS
                self._failures = 0
        logger.warning("judge_unavailable_using_heuristics", extra={"error": str(exc)})

    def _record_success(self) -> None:
        with self._lock:
            self._failures = 0
