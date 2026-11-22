import logging
from typing import Any, cast

from app.core.config import get_settings
from app.providers.llm.chat_base import ChatLLMProvider

logger = logging.getLogger(__name__)


class GroqProvider(ChatLLMProvider):
    name = "groq"

    def __init__(self, api_key: str, model: str) -> None:
        self.model = model
        super().__init__()
        from groq import Groq

        self.api_key = api_key
        self.client = Groq(api_key=api_key, timeout=get_settings().llm_call_timeout_seconds)

    def _chat_completion(
        self,
        messages: list[dict[str, str]],
        *,
        temperature: float,
        max_tokens: int,
        json_mode: bool = False,
    ) -> str:
        kwargs = {}
        if json_mode:
            kwargs["response_format"] = {"type": "json_object"}
        response = cast(Any, self.client).chat.completions.create(
            model=self.model,
            messages=messages,
            temperature=temperature,
            max_tokens=max_tokens,
            **kwargs,
        )
        return response.choices[0].message.content or ""
