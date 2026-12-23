from abc import ABC, abstractmethod

from app.schemas.critic_schema import CriticDirectiveSchema


class BaseLLMProvider(ABC):
    name: str = "base"
    model: str = ""

    @abstractmethod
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
        raise NotImplementedError

    @abstractmethod
    def generate_critic_feedback(
        self, text: str, scores: dict[str, float], rationales: dict[str, str] | None = None
    ) -> list[CriticDirectiveSchema]:
        raise NotImplementedError

    @property
    def supports_json_completion(self) -> bool:
        """True when ``complete_json`` calls a real model (the judge/moderator need this)."""
        return False

    def complete_json(self, system: str, user: str, *, max_tokens: int = 900, purpose: str = "judge") -> str | None:
        """Run one temperature-0 JSON completion. Providers without a model return None."""
        return None
