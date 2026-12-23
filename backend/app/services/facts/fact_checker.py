"""Compare every factual claim in generated copy with what the user actually told us."""

import json
from dataclasses import dataclass

from pydantic import BaseModel, Field

from app.core.cache import cache
from app.core.circuit_breaker import CircuitBreaker
from app.core.config import get_settings
from app.core.prompting import DATA_NOTICE, wrap_data
from app.providers.llm.base_llm_provider import BaseLLMProvider
from app.schemas.fact_schema import FactCheckResult, FactIssue
from app.services.facts.number_rules import check_numbers
from app.services.scoring.json_judge import ask_json
from app.utils.hash_utils import stable_hash

PROMPT_VERSION = "f1"  # bump when the wording changes: it is part of the cache key

CHECK_PROMPT = (
    "You are a strict fact-checker for advertising. SOURCE is everything the advertiser told us. COPY was "
    "written from it. List every factual claim in COPY and decide whether SOURCE supports it. " + DATA_NOTICE + "\n"
    "A factual claim is anything a customer could hold the advertiser to: price, discount, quantity, time, "
    "place, availability, scarcity, feature, material, service offered, guarantee, result, or who it is for.\n"
    "NOT supported:\n"
    "- anything SOURCE does not say, even if it is plausible or typical for such a product;\n"
    "- a changed condition: 'plans start at $49' does not support 'for $49'; 'up to 30%' does not support '30% off';\n"
    "- a detail attached to the wrong thing, or made more frequent, more certain or more extensive.\n"
    "Supported or not a factual claim, so do not flag:\n"
    "- a paraphrase that keeps the meaning, or an obvious consequence of it;\n"
    "- questions, invitations, calls to action, and naming a feeling or problem the reader may have;\n"
    "- plain opinion or figurative language no customer would take literally.\n"
    'Return JSON only: {"claims": [{"quote": "<exact words from COPY>", "supported": true|false, '
    '"problem": "<if unsupported: what SOURCE says or does not say, one short sentence>"}]}.'
)
REPAIR_PROMPT = (
    "You correct advertising copy. COPY contains claims that SOURCE does not support, listed in PROBLEMS. "
    "Rewrite COPY so each problem is removed or stated exactly as SOURCE does. Keep the hook, tone, length and "
    "everything that was right. Add no new facts. " + DATA_NOTICE + ' Return JSON only: {"copy": "<corrected copy>"}.'
)


@dataclass(frozen=True)
class FactSource:
    text: str | None
    brief: str | None
    brand_terms: tuple[str, ...] = ()

    def as_text(self) -> str:
        parts = [("Original copy", self.text), ("Brief", self.brief), ("Brand terms", ", ".join(self.brand_terms))]
        return "\n".join(f"{label}: {value}" for label, value in parts if value)


@dataclass(frozen=True)
class FactReport:
    issues: tuple[FactIssue, ...]
    llm_checked: bool


class _Claim(BaseModel):
    quote: str = Field(min_length=1, max_length=600)
    supported: bool
    problem: str = Field(default="", max_length=600)


class _Claims(BaseModel):
    claims: list[_Claim]


class _Correction(BaseModel):
    copy_text: str = Field(alias="copy", min_length=1, max_length=4000)


class FactChecker:
    def __init__(self, checker: BaseLLMProvider, writer: BaseLLMProvider) -> None:
        self.checker = checker
        self.writer = writer
        self.checker_breaker = CircuitBreaker()
        self.writer_breaker = CircuitBreaker()

    def check(self, copy: str, source: FactSource) -> FactReport:
        """Number rules always run; the model adds every other kind of claim when it is available."""
        facts = source.as_text()
        issues = check_numbers(copy, facts)
        found = self._ask_model(copy, facts)
        if found is None:
            return FactReport(tuple(issues), llm_checked=False)
        known = " ".join(issue.quote.lower() for issue in issues)
        issues.extend(issue for issue in found if issue.quote.lower() not in known)
        return FactReport(tuple(issues), llm_checked=True)

    def result(self, copy: str, source: FactSource) -> FactCheckResult:
        report = self.check(copy, source)
        return FactCheckResult(
            status="rejected" if report.issues else "passed",
            engine="llm" if report.llm_checked else "rules",
            issues=list(report.issues),
        )

    def repair(self, copy: str, issues: tuple[FactIssue, ...], source: FactSource) -> str | None:
        problems = "\n".join(f'- "{issue.quote}": {issue.problem}' for issue in issues)
        user = (
            f"SOURCE:\n{wrap_data('source', source.as_text())}\n\nCOPY:\n{wrap_data('copy', copy)}\n\n"
            f"PROBLEMS:\n{wrap_data('problems', problems)}"
        )
        answer = ask_json(
            self.writer, self.writer_breaker, _Correction, REPAIR_PROMPT, user, max_tokens=700, purpose="repair"
        )
        return answer.copy_text.strip() if answer else None

    def _ask_model(self, copy: str, facts: str) -> list[FactIssue] | None:
        parts = [copy, facts, self.checker.name, self.checker.model]
        key = f"nisf:facts:{PROMPT_VERSION}:{stable_hash(json.dumps(parts, ensure_ascii=False))}"
        cached = cache.get(key)
        if cached is not None:
            return [FactIssue(**issue) for issue in cached]
        user = f"SOURCE:\n{wrap_data('source', facts)}\n\nCOPY:\n{wrap_data('copy', copy)}"
        answer = ask_json(
            self.checker, self.checker_breaker, _Claims, CHECK_PROMPT, user, max_tokens=900, purpose="fact_check"
        )
        if answer is None:
            return None
        issues = [
            FactIssue(quote=claim.quote.strip(), problem=claim.problem.strip() or "Your text does not say this.")
            for claim in answer.claims
            if not claim.supported
        ]
        cache.set(key, [issue.model_dump() for issue in issues], get_settings().judge_cache_ttl_seconds)
        return issues
