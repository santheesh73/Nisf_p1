import logging
from dataclasses import dataclass

from app.core.config import get_settings
from app.core.exceptions import UnsupportedLanguageError
from app.core.parallel import parallel_map
from app.prompts.prompt_builder import PromptBuilder
from app.providers.llm import get_llm_provider
from app.providers.llm.local_provider import LocalLLMProvider
from app.schemas.critic_schema import CriticDirectiveSchema
from app.services.safety import SafetyService
from app.utils.language import is_probably_english
from app.utils.text_quality import (
    has_placeholder_text,
    instagram_persuasive_quality_bonus,
    polish_marketing_copy,
    quality_penalty,
)

logger = logging.getLogger(__name__)

OFFLINE_LANGUAGE_MESSAGE = (
    "The offline template provider only writes English copy, and this text looks non-English. "
    "Configure an LLM provider (LLM_PROVIDER plus an API key) to optimize copy in other languages."
)


def ensure_language_supported(provider_name: str, *texts: str | None) -> None:
    """Refuse non-English input when only the English-only offline provider is available."""
    if provider_name != "local":
        return
    combined = " ".join(text for text in texts if text)
    if combined and not is_probably_english(combined):
        raise UnsupportedLanguageError(OFFLINE_LANGUAGE_MESSAGE)


@dataclass(frozen=True)
class GenerationSpec:
    """One generation call: rewrite ``text`` (a parent variant or the original) from one angle."""

    text: str | None
    count: int
    angle: str | None = None
    directives: tuple[CriticDirectiveSchema, ...] = ()
    parent_id: str | None = None


@dataclass(frozen=True)
class GeneratedCopy:
    text: str
    source: str  # provider that really wrote it ("local" after a fallback)
    angle: str | None = None
    parent_id: str | None = None


class GenerationService:
    def __init__(self) -> None:
        self.provider = get_llm_provider()
        self.prompt_builder = PromptBuilder()
        self.safety = SafetyService(provider=self.provider)
        self._last_provider_name = self.provider.name
        self._last_model_name = self._configured_model_name(self.provider.name)

    @property
    def provider_name(self) -> str:
        return self._last_provider_name

    @property
    def model_name(self) -> str:
        return self._last_model_name

    def _configured_model_name(self, provider_name: str) -> str:
        settings = get_settings()
        provider_models = {
            "groq": settings.groq_model,
            "openai": settings.openai_model,
            "gemini": settings.gemini_model,
            "huggingface": settings.huggingface_text_model,
            "local": settings.local_model,
        }
        return provider_models.get(provider_name, settings.local_model)

    def generate_batch(
        self,
        specs: list[GenerationSpec],
        brief: str | None,
        content_type: str,
        tone: str,
        platform: str,
        brand_terms: list[str] | None = None,
    ) -> list[GeneratedCopy]:
        """Run several generation calls in parallel; a failed call only costs its own variants."""

        def run(spec: GenerationSpec) -> list[GeneratedCopy] | Exception:
            try:
                texts, source = self._generate(
                    spec.text,
                    brief,
                    content_type,
                    tone,
                    platform,
                    spec.count,
                    brand_terms,
                    list(spec.directives),
                    angle=spec.angle,
                    pad=False,
                )
            except Exception as exc:
                logger.warning("generation_call_failed", extra={"angle": spec.angle, "error": str(exc)})
                return exc
            # A template fallback did not follow the angle, so don't label it as if it had.
            angle = None if source == "local" else spec.angle
            return [GeneratedCopy(text, source, angle, spec.parent_id) for text in texts]

        outcomes = parallel_map(run, specs)
        failures = [outcome for outcome in outcomes if isinstance(outcome, Exception)]
        if failures and len(failures) == len(outcomes):
            raise failures[0]
        copies: list[GeneratedCopy] = []
        for outcome in outcomes:
            if not isinstance(outcome, Exception):
                copies.extend(outcome)
        return copies

    def generate_variants(
        self,
        text: str | None,
        brief: str | None,
        content_type: str,
        tone: str,
        platform: str,
        count: int,
        brand_terms: list[str] | None = None,
        directives: list[CriticDirectiveSchema] | None = None,
    ) -> list[str]:
        variants, _ = self._generate(text, brief, content_type, tone, platform, count, brand_terms, directives)
        return variants

    def _generate(
        self,
        text: str | None,
        brief: str | None,
        content_type: str,
        tone: str,
        platform: str,
        count: int,
        brand_terms: list[str] | None = None,
        directives: list[CriticDirectiveSchema] | None = None,
        angle: str | None = None,
        pad: bool = True,
    ) -> tuple[list[str], str]:
        """Return ``(variants, provider that wrote them)``.

        ``pad=False`` (the optimizer) returns only what the provider wrote: canned templates must never be
        mixed into LLM output and mistaken for it.
        """
        ensure_language_supported(self.provider.name, text, brief)
        # Untrusted input is sanitised once here; providers wrap it in delimited data blocks.
        source = self.safety.sanitize_input(self.prompt_builder.build_source(text, brief))
        brand_terms = [self.safety.sanitize_input(term) for term in brand_terms or []] or None
        directives = [
            directive.model_copy(
                update={"rewrite_instruction": self.safety.sanitize_input(directive.rewrite_instruction)}
            )
            for directive in directives or []
        ] or None
        raw_variants = self.provider.generate_variants(
            source_text=source,
            content_type=content_type,
            tone=tone,
            platform=platform,
            count=count,
            brand_terms=brand_terms,
            directives=directives,
            **({"angle": angle} if angle else {}),
        )
        actual_provider = getattr(self.provider, "last_provider_name", self.provider.name)
        self._last_provider_name = actual_provider
        self._last_model_name = getattr(self.provider, "last_model_name", self._configured_model_name(actual_provider))
        cleaned: list[str] = []
        for variant in raw_variants:
            copy = polish_marketing_copy(
                variant,
                content_type=content_type,
                tone=tone,
                platform=platform,
                brand_terms=brand_terms,
            )
            if (
                copy
                and not has_placeholder_text(copy)
                and copy not in cleaned
                and self.safety.check_output(copy)["safe"]  # post-generation moderation
            ):
                cleaned.append(copy)
        if not pad:
            return cleaned[:count], actual_provider
        if self.provider.name != "local" and self._needs_quality_floor(content_type, tone, platform, brand_terms):
            local_candidates = LocalLLMProvider().generate_variants(
                source_text=source,
                content_type=content_type,
                tone=tone,
                platform=platform,
                count=count,
                brand_terms=brand_terms,
                directives=directives,
            )
            self._append_clean_unique(cleaned, local_candidates, content_type, tone, platform, brand_terms, count * 2)
            cleaned = sorted(
                cleaned,
                key=lambda copy: self._quality_key(copy, content_type, tone, platform, brand_terms),
                reverse=True,
            )
        padded = self._ensure_requested_count(
            cleaned[:count],
            source,
            content_type,
            tone,
            platform,
            count,
            brand_terms,
            directives,
        )
        return padded, actual_provider

    def _ensure_requested_count(
        self,
        variants: list[str],
        source: str,
        content_type: str,
        tone: str,
        platform: str,
        count: int,
        brand_terms: list[str] | None,
        directives: list[CriticDirectiveSchema] | None,
    ) -> list[str]:
        if len(variants) >= count:
            return variants[:count]

        local_variants = LocalLLMProvider().generate_variants(
            source_text=source,
            content_type=content_type,
            tone=tone,
            platform=platform,
            count=count,
            brand_terms=brand_terms,
            directives=directives,
        )
        self._append_clean_unique(variants, local_variants, content_type, tone, platform, brand_terms, count)

        if len(variants) < count:
            self._append_clean_unique(
                variants,
                self._last_resort_variants(source, content_type, tone, platform, brand_terms, count),
                content_type,
                tone,
                platform,
                brand_terms,
                count,
            )
        return variants[:count]

    def _append_clean_unique(
        self,
        variants: list[str],
        candidates: list[str],
        content_type: str,
        tone: str,
        platform: str,
        brand_terms: list[str] | None,
        count: int,
    ) -> None:
        seen = {variant.lower() for variant in variants}
        for candidate in candidates:
            copy = polish_marketing_copy(
                candidate,
                content_type=content_type,
                tone=tone,
                platform=platform,
                brand_terms=brand_terms,
            )
            key = copy.lower()
            if not copy or key in seen or has_placeholder_text(copy):
                continue
            variants.append(copy)
            seen.add(key)
            if len(variants) == count:
                return

    def _last_resort_variants(
        self,
        source: str,
        content_type: str,
        tone: str,
        platform: str,
        brand_terms: list[str] | None,
        count: int,
    ) -> list[str]:
        brand = ", ".join(brand_terms or []) or "the offer"
        ctas = ["Tap to explore today", "See what it can do", "Discover the upgrade", "Try it today", "Learn more"]
        angles = [
            f"Your day moves fast. Choose {brand} for smoother work, sharper moments, and faster everyday tasks.",
            f"Make every scroll, shot, and task feel easier with {brand} built around practical daily benefits.",
            f"From work mode to weekend plans, {brand} helps keep your mobile experience quick and reliable.",
            f"Upgrade the way you work, create, and stay connected with {brand} made for modern routines.",
            f"Get a clearer, faster way to move through the day with {brand} and benefits you can feel.",
        ]
        return [f"{angle} {ctas[index % len(ctas)]}." for index, angle in enumerate(angles[:count])]

    def _needs_quality_floor(
        self,
        content_type: str,
        tone: str,
        platform: str,
        brand_terms: list[str] | None,
    ) -> bool:
        terms = {term.strip().lower() for term in brand_terms or [] if term.strip()}
        return (
            (content_type or "").lower() in {"ad_copy", "social_media"}
            and (tone or "").lower() == "persuasive"
            and (platform or "").lower() == "instagram"
            and "smartphone" in terms
        )

    def _quality_key(
        self,
        copy: str,
        content_type: str,
        tone: str,
        platform: str,
        brand_terms: list[str] | None,
    ) -> float:
        return instagram_persuasive_quality_bonus(copy, brand_terms, content_type, tone, platform) - quality_penalty(
            copy,
            brand_terms=brand_terms,
            content_type=content_type,
            tone=tone,
            platform=platform,
        )
