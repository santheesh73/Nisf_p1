"""Copy styling helpers (tone, CTA, platform/content adaptation) for the local provider."""

import re

from app.providers.llm.local_text_analysis import TextAnalysisMixin
from app.schemas.critic_schema import CriticDirectiveSchema
from app.utils.text_quality import clean_final_copy


class CopyStyleMixin(TextAnalysisMixin):
    def _brand_phrase(self, brand_terms: list[str] | None) -> str:
        terms = [term.strip() for term in brand_terms or [] if term.strip()]
        if not terms:
            return ""
        lowered = {term.lower() for term in terms}
        if {"ai-powered", "smartphone"}.issubset(lowered):
            return "an AI-powered smartphone"
        if len(terms) == 1:
            return terms[0]
        return ", ".join(terms[:-1]) + f", and {terms[-1]}"

    def _content_type_tail(self, content_type: str, index: int) -> str:
        normalized = content_type.lower()
        if normalized == "email":
            return " with a clear reason to click"
        if normalized in {"ad", "ad_copy", "headline", "marketing", "tagline"}:
            return ""
        return ""

    def _normalize_tone(self, tone: str) -> str:
        normalized = (tone or "clear").strip().lower()
        if normalized in self.SUPPORTED_TONES:
            return normalized
        if normalized in {"confident", "energetic"}:
            return "bold"
        if normalized in {"premium", "elegant"}:
            return "luxury"
        return "clear"

    def _cta(self, platform: str, tone: str) -> str:
        platform = platform.lower()
        if tone == "urgent":
            return "Upgrade now"
        if tone == "luxury":
            return "Experience it today"
        if tone == "educational":
            return "Learn more today"
        if tone == "professional":
            return "Explore the upgrade"
        if tone == "playful":
            return "Tap in today"
        if platform == "instagram":
            return "Tap to explore today"
        if platform == "linkedin":
            return "See how it can work for your team"
        if platform == "email":
            return "Explore the offer now"
        return "Discover the smarter way today"

    def _directive_tail(self, directives: list[CriticDirectiveSchema] | None) -> str:
        if not directives:
            return ""
        focus = directives[0].rewrite_instruction.rstrip(".")
        return ""

    def _polish(self, text: str, content_type: str, platform: str) -> str:
        clean = clean_final_copy(" ".join(text.split()))
        clean = self._replace_generic_phrases(clean)
        clean = clean.replace(" .", ".").replace("..", ".")
        if content_type.lower() == "ad_copy" and platform.lower() == "instagram":
            sentences = [sentence.strip() for sentence in clean.split(".") if sentence.strip()]
            clean = ". ".join(sentences[:3])
            if clean and not clean.endswith("."):
                clean += "."
        return clean

    def _benefit_phrase(
        self, feature: str, brand_terms: list[str] | None, platform: str, context: dict[str, bool]
    ) -> str:
        lowered_terms = {term.lower() for term in brand_terms or []}
        if {"ai-powered", "smartphone", "mobile experience"}.issubset(lowered_terms):
            if platform.lower() == "instagram":
                return "smoother work, sharper photos, and faster everyday tasks"
            return "smoother work, sharper moments, and faster everyday actions"
        if not feature:
            return "clearer results and easier everyday use"
        if "smoother work, sharper moments" in feature:
            return feature
        if context.get("readability"):
            return self._shorten_benefit(feature)
        return feature

    def _shorten_benefit(self, feature: str) -> str:
        compact = feature.replace(" and ", ", ")
        words = compact.split()
        if len(words) <= 6:
            return compact
        return " ".join(words[:6]).rstrip(",")

    def _apply_context(
        self,
        copy: str,
        style: str,
        subject: str,
        brand_terms: list[str] | None,
        platform: str,
        content_type: str,
        context: dict[str, bool],
        index: int,
    ) -> str:
        normalized_platform = (platform or "web").lower()
        normalized_type = (content_type or "marketing").lower()
        result = copy

        if (
            normalized_platform == "instagram"
            and normalized_type in {"ad_copy", "social_media"}
            and style == "hook"
        ):
            result = self.INSTAGRAM_HOOKS[index % len(self.INSTAGRAM_HOOKS)]

        if context.get("clarity"):
            result = self._make_more_direct(result, subject)
        if context.get("engagement"):
            result = self._boost_engagement(result, normalized_platform, style, index)
        if context.get("emotional_resonance"):
            result = self._add_emotional_pull(result)
        if context.get("brand_fit"):
            result = self._add_brand_term_naturally(result, brand_terms)
        if context.get("readability"):
            result = self._simplify(result)

        return result

    def _make_more_direct(self, text: str, subject: str) -> str:
        direct = text.replace(
            "brings a more dependable way to handle busy days",
            f"is built for busy days with {subject}",
        )
        return direct.replace(
            "Upgrade the way you work, create, and stay connected",
            "Work faster, create sharper, and get more done",
        )

    def _boost_engagement(self, text: str, platform: str, style: str, index: int) -> str:
        if platform == "instagram" and style in {"hook", "benefit"}:
            return [
                "Your day moves fast. Your phone should too.",
                "Upgrade every scroll, shot, and task.",
                "Work fast. Shoot sharp. Stay in flow.",
                "Busy day? This upgrade keeps up.",
                "Do more between your first tap and last task.",
            ][index % 5]
        return text

    def _add_emotional_pull(self, text: str) -> str:
        if any(
            word in text.lower() for word in ("confidence", "control", "ease", "creative", "focus")
        ):
            return text
        return f"{text.rstrip('.')} and feel more in control through every part of the day."

    def _add_brand_term_naturally(self, text: str, brand_terms: list[str] | None) -> str:
        terms = [term.strip() for term in brand_terms or [] if term.strip()]
        if not terms:
            return text
        if any(term.lower() in text.lower() for term in terms):
            return text
        return f"{text.rstrip('.')} Built around {terms[0]}."

    def _simplify(self, text: str) -> str:
        simplified = text.replace("designed for", "built for")
        simplified = simplified.replace("discover", "see")
        sentences = [sentence.strip() for sentence in simplified.split(".") if sentence.strip()]
        compact = []
        for sentence in sentences:
            words = sentence.split()
            if len(words) > 14:
                compact.append(" ".join(words[:14]).rstrip(","))
            else:
                compact.append(sentence)
        return ". ".join(compact) + ("." if compact else "")

    def _replace_generic_phrases(self, text: str) -> str:
        clean = text
        replacements = {
            "revolutionize your daily life": "make everyday tasks faster and easier",
            "unlock your potential": "get more done every day",
            "take it to the next level": "upgrade the way you work and create",
            "cutting-edge": "advanced",
            "game-changing": "worth the upgrade",
            "innovative solution": "practical upgrade",
            "smarter way to interact": "faster everyday use",
            "create and innovate": "create with less friction",
            "seamless experience": "smooth experience",
            "empower your journey": "help you stay in control",
            "transform your world": "improve your everyday routine",
        }
        for phrase, replacement in replacements.items():
            clean = re.sub(re.escape(phrase), replacement, clean, flags=re.IGNORECASE)
        return clean

    def _adapt_for_content_type(self, copy: str, content_type: str, index: int) -> str:
        normalized = (content_type or "marketing").lower()
        if normalized == "email":
            return f"Subject: A smarter upgrade for your day. {copy}"
        if normalized == "product_description":
            return f"{copy} It pairs practical features with clear everyday benefits."
        if normalized == "blog_intro":
            return f"Modern routines ask more from every device. {copy}"
        if normalized == "landing_page_headline":
            return self._shorten(copy, 14)
        if normalized == "cta":
            return [
                "Discover the upgrade",
                "Explore it today",
                "Make the switch",
                "Start smarter",
                "Upgrade now",
            ][index % 5]
        if normalized == "microcopy":
            return [
                "Continue with confidence",
                "Your upgrade is ready",
                "See the smarter option",
                "Tap to explore",
                "Start here",
            ][index % 5]
        if normalized == "social_media":
            return copy.replace(". ", ".\n")
        return copy

    def _adapt_for_platform(self, copy: str, platform: str, tone: str) -> str:
        normalized = (platform or "web").lower()
        if normalized == "instagram":
            return copy
        if normalized == "linkedin":
            return copy.replace("Your day", "Modern work").replace("every tap", "every workflow")
        if normalized == "google_ads":
            return self._shorten(copy, 18)
        if normalized == "youtube":
            return f"Ready for the upgrade? {copy}"
        if normalized in {"x_twitter", "x", "twitter"}:
            return self._shorten(copy, 20)
        if normalized == "email" and tone != "playful":
            return copy.replace("Tap", "Click")
        return copy

    def _add_cta(
        self, copy: str, content_type: str, platform: str, tone: str, cta: str, index: int
    ) -> str:
        normalized_type = (content_type or "marketing").lower()
        if normalized_type in {
            "product_description",
            "blog_intro",
            "landing_page_headline",
            "microcopy",
            "cta",
        }:
            return copy
        if copy.rstrip().endswith((".", "!", "?")):
            return f"{copy} {cta}."
        return f"{copy}. {cta}."

    def _shorten(self, copy: str, max_words: int) -> str:
        words = copy.split()
        if len(words) <= max_words:
            return copy
        return " ".join(words[:max_words]).rstrip(" ,;:")
