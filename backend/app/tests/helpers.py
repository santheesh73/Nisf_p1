"""Test doubles for LLM-backed components."""

import json

from app.core.constants import SCORE_DIMENSIONS
from app.providers.llm.chat_base import ChatLLMProvider


class ScriptedProvider(ChatLLMProvider):
    """ChatLLMProvider whose completions come from a script (list of strings or exceptions)."""

    name = "scripted"
    model = "scripted-model"

    def __init__(self, replies=None) -> None:
        super().__init__()
        self.replies = list(replies or [])
        self.calls: list[dict] = []

    def _chat_completion(self, messages, *, temperature, max_tokens, json_mode=False) -> str:
        self.calls.append({"messages": messages, "temperature": temperature, "json_mode": json_mode})
        reply = self.replies.pop(0) if self.replies else ""
        if isinstance(reply, Exception):
            raise reply
        return reply


def judge_json(scores: dict[str, float] | float = 80, evidence: str = "") -> str:
    """A valid judge response; ``scores`` may be one number for every dimension or a per-dimension dict."""
    per = scores if isinstance(scores, dict) else dict.fromkeys(SCORE_DIMENSIONS, scores)
    return json.dumps(
        {
            "dimensions": {
                name: {"score": per.get(name, 50), "rationale": f"{name} rationale.", "evidence": evidence}
                for name in SCORE_DIMENSIONS
            }
        }
    )
