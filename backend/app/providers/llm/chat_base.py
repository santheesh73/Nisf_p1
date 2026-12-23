"""Shared behaviour for providers backed by a chat-completion API (Groq, OpenAI, Gemini, HF)."""

import ast
import json
import logging
import re
import threading
import time
from abc import abstractmethod
from dataclasses import asdict
from typing import Any

from pydantic import BaseModel, Field, ValidationError

from app.core.config import get_settings
from app.core.constants import SCORE_DIMENSIONS
from app.core.llm_usage import LLMCall, record_call
from app.core.pacing import wait_for_slot
from app.prompts.prompt_builder import PromptBuilder
from app.providers.llm.base_llm_provider import BaseLLMProvider
from app.providers.llm.local_provider import LocalLLMProvider
from app.schemas.critic_schema import CriticDirectiveSchema
from app.utils.text_quality import clean_final_copy, has_internal_notes, has_placeholder_text

logger = logging.getLogger(__name__)

MAX_DIRECTIVES = 3


class _DirectiveItem(BaseModel):
    target_dimension: str
    issue: str = Field(min_length=1, max_length=400)
    rewrite_instruction: str = Field(min_length=1, max_length=600)
    priority: int = Field(ge=1, le=10)
    risk_level: str = "medium"


class _DirectiveEnvelope(BaseModel):
    directives: list[_DirectiveItem] = Field(min_length=1)


class ChatLLMProvider(BaseLLMProvider):
    """Template-method base: subclasses implement only ``_chat_completion``."""

    def __init__(self) -> None:
        settings = get_settings()
        self.fallback = LocalLLMProvider()
        self.prompts = PromptBuilder()
        self._per_thread = threading.local()  # one provider instance serves parallel calls
        self.allow_fallback = bool(settings.allow_llm_fallback)
        self.max_retries = max(0, int(settings.llm_max_retries))

    # -- per-call state (thread-local) --------------------------------------------------
    @property
    def last_provider_name(self) -> str:
        """Who really produced the last generation in this thread (differs after a fallback)."""
        return getattr(self._per_thread, "provider_name", self.name)

    @property
    def last_model_name(self) -> str:
        return getattr(self._per_thread, "model_name", self.model)

    def _set_last(self, provider_name: str, model_name: str) -> None:
        self._per_thread.provider_name = provider_name
        self._per_thread.model_name = model_name

    def _report_tokens(self, prompt: int | None, completion: int | None) -> None:
        """Subclasses call this from ``_chat_completion`` with the usage the API returned."""
        self._per_thread.tokens = (prompt, completion)

    def _complete(
        self,
        messages: list[dict[str, str]],
        *,
        purpose: str,
        temperature: float,
        max_tokens: int,
        json_mode: bool = False,
    ) -> str:
        """Run one completion and record its tokens, latency and outcome."""
        self._per_thread.tokens = (None, None)
        wait_for_slot(f"{self.name}/{self.model}", get_settings().llm_requests_per_minute)
        started = time.perf_counter()
        ok = False
        try:
            content = self._chat_completion(
                messages, temperature=temperature, max_tokens=max_tokens, json_mode=json_mode
            )
            ok = True
            return content
        finally:
            prompt_tokens, completion_tokens = self._per_thread.tokens
            call = LLMCall(
                purpose=purpose,
                provider=self.name,
                model=self.model,
                ok=ok,
                latency_ms=round((time.perf_counter() - started) * 1000, 1),
                prompt_tokens=prompt_tokens,
                completion_tokens=completion_tokens,
            )
            record_call(call)
            logger.info("llm_call", extra={**asdict(call), "cost_usd": call.cost_usd})

    # -- to implement ----------------------------------------------------------------
    @abstractmethod
    def _chat_completion(
        self,
        messages: list[dict[str, str]],
        *,
        temperature: float,
        max_tokens: int,
        json_mode: bool = False,
    ) -> str:
        raise NotImplementedError

    @property
    def supports_json_completion(self) -> bool:
        return True

    # -- JSON completion (judge / moderation) -----------------------------------------
    def complete_json(self, system: str, user: str, *, max_tokens: int = 900, purpose: str = "judge") -> str | None:
        messages = [{"role": "system", "content": system}, {"role": "user", "content": user}]
        content = self._complete(messages, purpose=purpose, temperature=0.0, max_tokens=max_tokens, json_mode=True)
        return content or None

    # -- generation -------------------------------------------------------------------
    def generate_variants(
        self,
        source_text: str,
        content_type: str,
        tone: str,
        platform: str,
        count: int,
        brand_terms: list[str] | None = None,
        directives: list[CriticDirectiveSchema] | None = None,
        angle: str | None = None,
    ) -> list[str]:
        self._set_last(self.name, self.model)
        messages = self.prompts.generation_messages(
            source_text, content_type, tone, platform, count, brand_terms, directives, angle
        )
        try:
            variants = self._request_variants(messages, count)
            if len(variants) < count:
                retry = list(messages)
                retry[-1] = {
                    "role": "user",
                    "content": (
                        f"{messages[-1]['content']}\n\nRetry requirement: return exactly {count} JSON string "
                        "items. Every item must be distinct, final user-facing copy, and contain no labels."
                    ),
                }
                variants = self._merge_unique(variants, self._request_variants(retry, count), count)
            if variants and len(variants) < count:
                variants = self._merge_unique(
                    variants,
                    self.fallback.generate_variants(
                        source_text, content_type, tone, platform, count, brand_terms, directives
                    ),
                    count,
                )
            if variants:
                return variants[:count]
            raise ValueError("no usable variants in the model response")
        except Exception as exc:
            if not self.allow_fallback:
                raise RuntimeError(f"{self.name} generation failed and local fallback is disabled.") from exc
            logger.warning("llm_generation_failed_falling_back", extra={"provider": self.name, "error": str(exc)})
        return self._fallback_variants(source_text, content_type, tone, platform, count, brand_terms, directives)

    def _request_variants(self, messages: list[dict[str, str]], count: int) -> list[str]:
        for attempt in range(self.max_retries + 1):
            try:
                content = self._complete(messages, purpose="generate", temperature=0.8, max_tokens=900)
                return self._parse_variants(content, count)
            except Exception as exc:
                if attempt >= self.max_retries:
                    raise
                logger.warning(
                    "llm_generation_retry",
                    extra={"provider": self.name, "attempt": attempt + 1, "error": str(exc)},
                )
        return []

    # -- critic -----------------------------------------------------------------------
    def generate_critic_feedback(
        self, text: str, scores: dict[str, float], rationales: dict[str, str] | None = None
    ) -> list[CriticDirectiveSchema]:
        """LLM critic. Raises on failure so CriticService can fall back to rule-based directives."""
        messages = self.prompts.critic_messages(text, scores, rationales)
        content = self._complete(messages, purpose="critic", temperature=0.0, max_tokens=700, json_mode=True)
        return self.parse_directives(content)

    @staticmethod
    def parse_directives(content: str) -> list[CriticDirectiveSchema]:
        match = re.search(r"\{[\s\S]*\}", content or "")
        if not match:
            raise ValueError("critic response contained no JSON object")
        try:
            envelope = _DirectiveEnvelope.model_validate(json.loads(match.group(0)))
        except (ValidationError, json.JSONDecodeError) as exc:
            raise ValueError(f"critic response failed validation: {exc}") from exc
        directives: list[CriticDirectiveSchema] = []
        seen: set[str] = set()
        for item in sorted(envelope.directives, key=lambda entry: entry.priority):
            dimension = item.target_dimension.strip().lower().replace(" ", "_")
            if dimension not in SCORE_DIMENSIONS or dimension in seen:
                continue
            seen.add(dimension)
            risk = item.risk_level.lower() if item.risk_level.lower() in {"low", "medium", "high"} else "medium"
            directives.append(
                CriticDirectiveSchema(
                    target_dimension=dimension,
                    issue=item.issue.strip(),
                    rewrite_instruction=item.rewrite_instruction.strip(),
                    priority=len(directives) + 1,
                    risk_level=risk,
                    source="llm",
                )
            )
            if len(directives) == MAX_DIRECTIVES:
                break
        if not directives:
            raise ValueError("critic response had no valid directives")
        return directives

    # -- parsing helpers --------------------------------------------------------------
    def _parse_variants(self, content: str, count: int) -> list[str]:
        candidates = self._parse_json_array(content) or self._parse_numbered_or_line_list(content)
        variants: list[str] = []
        for candidate in candidates:
            copy = clean_final_copy(candidate)
            if not copy or has_internal_notes(copy) or has_placeholder_text(copy):
                continue
            if copy not in variants:
                variants.append(copy)
            if len(variants) == count:
                break
        return variants

    @staticmethod
    def _parse_json_array(content: str) -> list[str]:
        clean = content.strip()
        match = re.search(r"\[[\s\S]*\]", clean)
        if match:
            clean = match.group(0)
        for parser in (json.loads, ast.literal_eval):
            try:
                parsed: Any = parser(clean)
            except Exception:
                continue
            if isinstance(parsed, list):
                return [str(item) for item in parsed if isinstance(item, str)]
        return []

    @staticmethod
    def _parse_numbered_or_line_list(content: str) -> list[str]:
        lines = []
        for line in content.splitlines():
            cleaned = re.sub(r"^\s*(?:[-*]|\d+[\).:-])\s*", "", line).strip().strip("\"'")
            if cleaned:
                lines.append(cleaned)
        if len(lines) > 1:
            return lines
        return [part.strip() for part in re.split(r"(?<=[.!?])\s+", content) if part.strip()]

    @staticmethod
    def _merge_unique(current: list[str], incoming: list[str], count: int) -> list[str]:
        merged = list(current)
        seen = {item.lower() for item in merged}
        for candidate in incoming:
            cleaned = clean_final_copy(candidate)
            key = cleaned.lower()
            if not cleaned or key in seen or has_internal_notes(cleaned) or has_placeholder_text(cleaned):
                continue
            merged.append(cleaned)
            seen.add(key)
            if len(merged) == count:
                break
        return merged

    def _fallback_variants(
        self,
        source_text: str,
        content_type: str,
        tone: str,
        platform: str,
        count: int,
        brand_terms: list[str] | None,
        directives: list[CriticDirectiveSchema] | None,
    ) -> list[str]:
        self._set_last(self.fallback.name, self.fallback.model)
        return self.fallback.generate_variants(
            source_text, content_type, tone, platform, count, brand_terms, directives
        )
