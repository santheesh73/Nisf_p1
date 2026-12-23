"""One JSON question to a model: validated answer, one retry for malformed JSON, breaker on outages."""

import json
import logging
import re
from typing import TypeVar

from pydantic import BaseModel, ValidationError

from app.core.circuit_breaker import CircuitBreaker
from app.providers.llm.base_llm_provider import BaseLLMProvider

logger = logging.getLogger(__name__)

Answer = TypeVar("Answer", bound=BaseModel)


def ask_json(
    provider: BaseLLMProvider,
    breaker: CircuitBreaker,
    schema: type[Answer],
    system: str,
    user: str,
    *,
    max_tokens: int,
    purpose: str,
) -> Answer | None:
    """Return the parsed answer, or None when the model is unavailable or answers unusably."""
    if not provider.supports_json_completion or not breaker.closed:
        return None
    for _attempt in range(2):
        try:
            raw = provider.complete_json(system, user, max_tokens=max_tokens, purpose=purpose)
        except Exception as exc:
            breaker.record_failure()
            logger.warning("llm_question_failed", extra={"purpose": purpose, "error": str(exc)})
            return None
        match = re.search(r"\{[\s\S]*\}", raw or "")
        if match:
            try:
                answer = schema.model_validate(json.loads(match.group(0)))
            except (ValidationError, json.JSONDecodeError):
                continue
            breaker.record_success()
            return answer
    breaker.record_failure()
    return None
