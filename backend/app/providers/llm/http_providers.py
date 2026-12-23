"""HTTP chat providers: OpenAI, Hugging Face (OpenAI-compatible router) and Gemini."""

import httpx

from app.core.config import get_settings
from app.providers.llm.chat_base import ChatLLMProvider

GEMINI_THINKING_HEADROOM_TOKENS = 2048


class _HTTPChatProvider(ChatLLMProvider):
    def __init__(self, api_key: str, model: str, client: httpx.Client | None = None) -> None:
        self.model = model
        super().__init__()
        self.api_key = api_key
        self.http = client or httpx.Client(timeout=get_settings().llm_call_timeout_seconds)


class OpenAICompatibleProvider(_HTTPChatProvider):
    base_url = "https://api.openai.com/v1"

    def _chat_completion(
        self,
        messages: list[dict[str, str]],
        *,
        temperature: float,
        max_tokens: int,
        json_mode: bool = False,
    ) -> str:
        body: dict = {"model": self.model, "messages": messages, "temperature": temperature, "max_tokens": max_tokens}
        if json_mode:
            body["response_format"] = {"type": "json_object"}
        response = self.http.post(
            f"{self.base_url}/chat/completions",
            headers={"Authorization": f"Bearer {self.api_key}"},
            json=body,
        )
        response.raise_for_status()
        payload = response.json()
        usage = payload.get("usage") or {}
        self._report_tokens(usage.get("prompt_tokens"), usage.get("completion_tokens"))
        return payload["choices"][0]["message"]["content"] or ""


class OpenAIProvider(OpenAICompatibleProvider):
    name = "openai"
    base_url = "https://api.openai.com/v1"


class HuggingFaceProvider(OpenAICompatibleProvider):
    name = "huggingface"
    base_url = "https://router.huggingface.co/v1"


class GeminiProvider(_HTTPChatProvider):
    name = "gemini"
    base_url = "https://generativelanguage.googleapis.com/v1beta"

    def _chat_completion(
        self,
        messages: list[dict[str, str]],
        *,
        temperature: float,
        max_tokens: int,
        json_mode: bool = False,
    ) -> str:
        system = "\n".join(m["content"] for m in messages if m["role"] == "system")
        contents = [{"role": "user", "parts": [{"text": m["content"]}]} for m in messages if m["role"] != "system"]
        # Current Gemini models think before answering, and those tokens count against the limit.
        config: dict = {"temperature": temperature, "maxOutputTokens": max_tokens + GEMINI_THINKING_HEADROOM_TOKENS}
        if json_mode:
            config["responseMimeType"] = "application/json"
        body: dict = {"contents": contents, "generationConfig": config}
        if system:
            body["systemInstruction"] = {"parts": [{"text": system}]}
        response = self.http.post(
            f"{self.base_url}/models/{self.model}:generateContent",
            headers={"x-goog-api-key": self.api_key},
            json=body,
        )
        response.raise_for_status()
        payload = response.json()
        usage = payload.get("usageMetadata") or {}
        answered = usage.get("candidatesTokenCount")
        if answered is not None:
            answered += usage.get("thoughtsTokenCount") or 0  # thinking tokens are billed as output
        self._report_tokens(usage.get("promptTokenCount"), answered)
        parts = payload["candidates"][0]["content"]["parts"]
        return "".join(part.get("text", "") for part in parts)
