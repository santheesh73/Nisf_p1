import logging

from app.providers.llm import get_llm_provider
from app.schemas.critic_schema import CriticDirectiveSchema
from app.schemas.score_schema import ScoreBreakdown
from app.services.critic.directive_builder import DirectiveBuilder

logger = logging.getLogger(__name__)


class CriticService:
    """LLM critic when a model is configured; rule-based DirectiveBuilder only as the fallback."""

    def __init__(self) -> None:
        self.provider = get_llm_provider()
        self.fallback = DirectiveBuilder()

    def critique(self, text: str, score: ScoreBreakdown) -> list[CriticDirectiveSchema]:
        scores = self._numeric(score)
        rationales = {name: detail.rationale for name, detail in score.details.items() if detail.rationale}
        try:
            directives = self.provider.generate_critic_feedback(text, scores, rationales)
            if directives:
                return directives
        except Exception as exc:
            logger.warning(
                "critic_failed_using_rule_fallback", extra={"provider": self.provider.name, "error": str(exc)}
            )
        return self.fallback.build(scores)

    def rule_based(self, score: ScoreBreakdown) -> list[CriticDirectiveSchema]:
        """Free directives without an LLM call."""
        return self.fallback.build(self._numeric(score))

    @staticmethod
    def _numeric(score: ScoreBreakdown) -> dict[str, float]:
        return {
            name: float(value)
            for name, value in score.model_dump().items()
            if isinstance(value, int | float) and not isinstance(value, bool)
        }
