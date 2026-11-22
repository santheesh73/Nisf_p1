"""Deterministic offline LLM provider: template-driven copy generation, no network."""

from app.core.config import get_settings
from app.providers.llm.base_llm_provider import BaseLLMProvider
from app.providers.llm.local_copy_style import CopyStyleMixin
from app.schemas.critic_schema import CriticDirectiveSchema


class LocalLLMProvider(CopyStyleMixin, BaseLLMProvider):
    name = "local"

    def __init__(self) -> None:
        self.model = get_settings().local_model

    def generate_variants(
        self,
        source_text: str,
        content_type: str,
        tone: str,
        platform: str,
        count: int,
        brand_terms: list[str] | None = None,
        directives: list[CriticDirectiveSchema] | None = None,
    ) -> list[str]:
        clean = self._clean_source(source_text)
        subject = self._subject(clean, brand_terms)
        features = self._features(clean, subject, brand_terms)
        selected_tone = self._normalize_tone(tone)
        cta = self._cta(platform, selected_tone)
        templates = self.TONE_TEMPLATES[selected_tone]
        context = self._directive_context(directives)
        variants = []
        for index, style in enumerate(self.STYLE_VARIANTS):
            copy = templates[style].format(
                subject=subject,
                subject_cap=self._capitalize_subject(subject),
                benefit=self._benefit_phrase(
                    features[index % len(features)], brand_terms, platform, context
                ),
            )
            copy = self._apply_context(
                copy, style, subject, brand_terms, platform, content_type, context, index
            )
            copy = self._adapt_for_content_type(copy, content_type, index)
            copy = self._adapt_for_platform(copy, platform, selected_tone)
            copy = self._add_cta(copy, content_type, platform, selected_tone, cta, index)
            variants.append(self._polish(copy, content_type, platform))
        return self._dedupe(variants)[:count]

    def generate_critic_feedback(
        self, text: str, scores: dict[str, float], rationales: dict[str, str] | None = None
    ) -> list[CriticDirectiveSchema]:
        directives: list[CriticDirectiveSchema] = []
        for priority, (dimension, score) in enumerate(
            sorted(scores.items(), key=lambda item: item[1])[:3], start=1
        ):
            if dimension == "attention_coefficient":
                continue
            directives.append(
                CriticDirectiveSchema(
                    target_dimension=dimension,
                    issue=f"{dimension.replace('_', ' ').title()} is below target at {score:.1f}.",
                    rewrite_instruction=self._rewrite_instruction(dimension),
                    priority=priority,
                    risk_level="medium" if score < 55 else "low",
                )
            )
        return directives or [
            CriticDirectiveSchema(
                target_dimension="engagement",
                issue="The content could invite a stronger action.",
                rewrite_instruction="Add a concrete benefit and direct call to action.",
                priority=1,
                risk_level="low",
            )
        ]

    def _directive_context(self, directives: list[CriticDirectiveSchema] | None) -> dict[str, bool]:
        targets = {(directive.target_dimension or "").lower() for directive in directives or []}
        return {
            "readability": "readability" in targets,
            "engagement": "engagement" in targets,
            "brand_fit": "brand_fit" in targets,
            "clarity": "clarity" in targets,
            "emotional_resonance": "emotional_resonance" in targets,
        }

    def _rewrite_instruction(self, dimension: str) -> str:
        instructions = {
            "engagement": "Strengthen the opening hook, make the first benefit more immediate, and end with a clearer CTA.",
            "clarity": "State the product and benefit more directly with concrete wording.",
            "emotional_resonance": "Connect the copy to speed, confidence, creativity, ease, or control without exaggeration.",
            "brand_fit": "Use the brand terms naturally and make them feel integral to the message.",
            "readability": "Shorten sentences, simplify word choice, and remove corporate filler.",
            "originality": "Use more distinctive wording, avoid generic claims, and prefer specific outcomes.",
            "safety": "Remove risky wording and keep the copy appropriate.",
        }
        return instructions.get(
            dimension, "Improve the weakest quality dimension while keeping the copy user-facing."
        )
