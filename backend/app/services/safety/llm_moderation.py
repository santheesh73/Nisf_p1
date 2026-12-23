"""Optional LLM moderation pass (``ENABLE_LLM_MODERATION=true``). Fails open; rules still apply."""

import json
import logging

from pydantic import BaseModel, ValidationError

from app.core.prompting import DATA_NOTICE, wrap_data
from app.providers.llm.base_llm_provider import BaseLLMProvider

logger = logging.getLogger(__name__)

SYSTEM_PROMPT = (
    "You are a content-safety classifier for marketing copy. " + DATA_NOTICE + " "
    'Reply with JSON only: {"flagged": boolean, "categories": [string]}. Flag hate, harassment, '
    "violence, self-harm, sexual content, illegal activity, deceptive or scam-like claims. "
    "Ordinary marketing hyperbole (e.g. 'killer deal') is NOT a violation."
)


class ModerationVerdict(BaseModel):
    flagged: bool
    categories: list[str] = []


class LLMModerator:
    def __init__(self, provider: BaseLLMProvider) -> None:
        self.provider = provider

    def check(self, text: str) -> dict | None:
        """Return ``{"safe", "flags"}`` or None when the LLM is unavailable/invalid."""
        try:
            raw = self.provider.complete_json(
                SYSTEM_PROMPT, wrap_data("copy", text), max_tokens=120, purpose="moderate"
            )
            if raw is None:
                return None
            verdict = ModerationVerdict.model_validate(json.loads(raw))
        except (ValidationError, ValueError, RuntimeError, OSError) as exc:
            logger.info("llm_moderation_unavailable", extra={"error": str(exc)})
            return None
        flags = [f"llm:{category}" for category in verdict.categories] or (["llm:flagged"] if verdict.flagged else [])
        return {"safe": not verdict.flagged, "flags": flags}
