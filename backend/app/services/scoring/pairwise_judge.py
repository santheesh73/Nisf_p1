"""Head-to-head comparison of two pieces of copy.

An LLM is far steadier at "which is better?" than at absolute scores, but it favours whichever text it
sees first. Every comparison therefore runs in both orders and only a verdict that survives the swap
counts; anything else is a tie.
"""

import json
import logging
import re
from dataclasses import dataclass
from typing import Literal

from pydantic import BaseModel, Field, ValidationError, field_validator

from app.core.cache import cache
from app.core.circuit_breaker import CircuitBreaker
from app.core.config import get_settings
from app.core.parallel import parallel_map
from app.core.prompting import DATA_NOTICE, wrap_data
from app.providers.llm.base_llm_provider import BaseLLMProvider
from app.services.scoring.rubric import CONTENT_TYPE_HINTS, PLATFORM_HINTS, TONE_HINTS
from app.utils.hash_utils import stable_hash

logger = logging.getLogger(__name__)

PROMPT_VERSION = "p1"  # bump when the wording changes: it is part of the cache key
MAX_TOKENS = 250

Winner = Literal["challenger", "incumbent", "tie"]


@dataclass(frozen=True)
class CopyContext:
    content_type: str
    tone: str
    platform: str
    brief: str | None = None
    brand_terms: tuple[str, ...] = ()


@dataclass(frozen=True)
class Verdict:
    winner: Winner
    engine: Literal["llm", "heuristic"]
    reason: str = ""


class _Answer(BaseModel):
    winner: Literal["A", "B", "TIE"]
    reason: str = Field(default="", max_length=600)

    @field_validator("winner", mode="before")
    @classmethod
    def _upper(cls, value: object) -> object:
        return value.strip().upper() if isinstance(value, str) else value


def _system_prompt(context: CopyContext) -> str:
    type_hint = CONTENT_TYPE_HINTS.get(context.content_type.lower(), CONTENT_TYPE_HINTS["marketing"])
    tone_hint = TONE_HINTS.get(context.tone.lower(), TONE_HINTS["clear"])
    platform_hint = PLATFORM_HINTS.get(context.platform.lower(), PLATFORM_HINTS["web"])
    return (
        "You compare two pieces of marketing copy, A and B, for the same campaign and decide which would "
        "work better on the target reader: clear offer, credible specifics, a reason to act, natural "
        "language, right tone. " + DATA_NOTICE + "\n\n"
        f"Context: {type_hint} Tone: {tone_hint}. Platform: {platform_hint}.\n"
        "Rules:\n"
        "- The order of A and B is random and means nothing. Longer is not better.\n"
        "- Penalise buzzwords, cliches, repetition, hype, and claims the brief does not support.\n"
        "- Answer TIE unless one is clearly better.\n"
        "- The reason describes what makes the winning copy work better. Never mention the letters A or B in it.\n"
        'Return JSON only: {"reason": "<one sentence>", "winner": "A" | "B" | "TIE"}.'
    )


class PairwiseJudge:
    def __init__(self, provider: BaseLLMProvider) -> None:
        self.provider = provider
        self.breaker = CircuitBreaker()

    def compare(self, challenger: str, incumbent: str, context: CopyContext) -> Verdict | None:
        """Return the verdict, or None when the model is unavailable or answers unusably."""
        if challenger.strip() == incumbent.strip():
            return Verdict("tie", "llm", "The two texts are identical.")
        if not self.provider.supports_json_completion or not self.breaker.closed:
            return None
        key = self._cache_key(challenger, incumbent, context)
        cached = cache.get(key)
        if cached:
            return Verdict(cached["winner"], "llm", cached["reason"])

        system = _system_prompt(context)
        answers = parallel_map(
            lambda pair: self._ask(system, *pair, context), [(challenger, incumbent), (incumbent, challenger)]
        )
        first, second = answers
        if first is None or second is None:
            return None
        verdict = self._combine(first, second)
        cache.set(key, {"winner": verdict.winner, "reason": verdict.reason}, get_settings().judge_cache_ttl_seconds)
        return verdict

    @staticmethod
    def _combine(first: _Answer, second: _Answer) -> Verdict:
        """``first`` saw the challenger as A, ``second`` saw it as B."""
        if first.winner == "A" and second.winner == "B":
            return Verdict("challenger", "llm", first.reason.strip())
        if first.winner == "B" and second.winner == "A":
            return Verdict("incumbent", "llm", first.reason.strip())
        return Verdict("tie", "llm", "No clear winner once the order was swapped.")

    def _ask(self, system: str, a: str, b: str, context: CopyContext) -> _Answer | None:
        user = (
            f"Campaign brief:\n{wrap_data('brief', context.brief or 'none')}\n\n"
            f"Brand terms:\n{wrap_data('brand_terms', ', '.join(context.brand_terms) or 'none')}\n\n"
            f"A:\n{wrap_data('A', a)}\n\nB:\n{wrap_data('B', b)}"
        )
        for _attempt in range(2):  # one retry, only for malformed JSON
            try:
                raw = self.provider.complete_json(system, user, max_tokens=MAX_TOKENS, purpose="compare")
            except Exception as exc:
                self.breaker.record_failure()
                logger.warning("pairwise_judge_unavailable", extra={"error": str(exc)})
                return None
            answer = self._parse(raw)
            if answer is not None:
                self.breaker.record_success()
                return answer
        self.breaker.record_failure()
        return None

    @staticmethod
    def _parse(raw: str | None) -> _Answer | None:
        match = re.search(r"\{[\s\S]*\}", raw or "")
        if not match:
            return None
        try:
            return _Answer.model_validate(json.loads(match.group(0)))
        except (ValidationError, json.JSONDecodeError):
            return None

    def _cache_key(self, challenger: str, incumbent: str, context: CopyContext) -> str:
        parts = [challenger, incumbent, *map(str, (context.content_type, context.tone, context.platform))]
        parts += [context.brief or "", *context.brand_terms, self.provider.name, self.provider.model, PROMPT_VERSION]
        return f"nisf:pair:{PROMPT_VERSION}:{stable_hash(json.dumps(parts, ensure_ascii=False))}"
