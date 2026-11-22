from app.core.config import get_settings
from app.providers.llm.base_llm_provider import BaseLLMProvider
from app.services.safety.content_moderation import ContentModeration
from app.services.safety.prompt_injection_filter import PromptInjectionFilter


class SafetyService:
    """Sanitise input before generation; moderate output after."""

    def __init__(self, provider: BaseLLMProvider | None = None) -> None:
        self.injection = PromptInjectionFilter()
        self.moderation = ContentModeration()
        self._provider = provider

    def sanitize_input(self, text: str) -> str:
        return self.injection.sanitize(text)

    def check_output(self, text: str) -> dict:
        moderation = self.moderation.check(text)
        flags = list(moderation["flags"])
        safe = moderation["safe"]
        engine = "rules"
        if get_settings().enable_llm_moderation and self._provider is not None:
            from app.services.safety.llm_moderation import LLMModerator

            verdict = LLMModerator(self._provider).check(text)
            if verdict is not None:
                engine = "rules+llm"
                safe = safe and verdict["safe"]
                flags.extend(flag for flag in verdict["flags"] if flag not in flags)
        injected = self.injection.is_suspicious(text)
        return {"safe": safe and not injected, "flags": flags, "prompt_injection": injected, "engine": engine}
