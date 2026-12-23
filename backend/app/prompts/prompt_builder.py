"""Prompt construction. User-supplied text is always wrapped in delimited data blocks."""

from app.core.formats import canonical_platform
from app.core.prompting import DATA_NOTICE, escape_data, wrap_data
from app.schemas.critic_schema import CriticDirectiveSchema

__all__ = ["DATA_NOTICE", "PromptBuilder", "escape_data", "wrap_data"]

GENERATION_SYSTEM_PROMPT = (
    "You are NISF's expert marketing copy generator. Return only polished user-facing copy variants. "
    "Do not include explanations, markdown tables, critic notes, internal reasoning, labels, or "
    "optimization instructions. " + DATA_NOTICE
)

CRITIC_SYSTEM_PROMPT = (
    "You are NISF's senior copy critic. You review marketing copy against scored dimensions and give "
    "prioritized, concrete rewrite directives. " + DATA_NOTICE + " Reply with JSON only."
)


# Distinct persuasive strategies, so one round explores different ideas instead of rewording one.
ANGLES: dict[str, str] = {
    "pain_point": "Open on a frustration the reader already feels, then show how the product removes it.",
    "outcome": "Lead with the concrete result the reader gets, before saying how it works.",
    "proof": "Lead with the most specific fact, number or guarantee ALREADY PRESENT in the source material.",
    "curiosity": "Open with a surprising but honest question or contrast that makes the reader want the next line.",
    "moment": "Put the reader in one specific, recognisable everyday moment where the product matters.",
}


class PromptBuilder:
    BANNED_PHRASES = (
        "revolutionize your life",
        "unlock your potential",
        "take it to the next level",
        "cutting-edge",
        "game-changing",
        "innovative solution",
        "smarter way to interact",
        "create and innovate",
        "seamless experience",
        "empower your journey",
        "transform your world",
    )

    def build_source(self, text: str | None, brief: str | None) -> str:
        if text and brief:
            return f"Source copy: {text}\nCampaign brief: {brief}"
        return text or f"Campaign brief: {brief}"

    def generation_messages(
        self,
        source_text: str,
        content_type: str,
        tone: str,
        platform: str,
        count: int,
        brand_terms: list[str] | None = None,
        directives: list[CriticDirectiveSchema] | None = None,
        angle: str | None = None,
    ) -> list[dict[str, str]]:
        return [
            {"role": "system", "content": GENERATION_SYSTEM_PROMPT},
            {
                "role": "user",
                "content": self.build_generation_prompt(
                    source_text, content_type, tone, platform, count, brand_terms, directives, angle
                ),
            },
        ]

    def build_generation_prompt(
        self,
        source_text: str,
        content_type: str,
        tone: str,
        platform: str,
        count: int,
        brand_terms: list[str] | None = None,
        directives: list[CriticDirectiveSchema] | None = None,
        angle: str | None = None,
    ) -> str:
        terms = ", ".join(brand_terms or []) or "none provided"
        directive_text = self.directive_summary(directives) or "none"
        angle_line = f"Persuasive angle for every variant: {ANGLES[angle]}\n" if angle else ""
        return (
            f"Generate exactly {count} distinct marketing copy variants as a JSON array of plain strings.\n\n"
            f"Source material (data):\n{wrap_data('source', source_text)}\n\n"
            f"Settings: content_type={content_type}; tone={tone}; platform={platform}.\n"
            f"Brand terms to use naturally when relevant (data):\n{wrap_data('brand_terms', terms)}\n\n"
            "Each variant must use clear, natural language, a distinct hook, a specific product benefit, "
            "strong readability, and a persuasive emotional angle grounded in real outcomes.\n"
            f"Apply this tone strongly: {self.tone_guidance(tone)}\n"
            f"{angle_line}"
            f"CTA rule: {self.cta_guidance(content_type)}\n"
            "Use only facts found in the source material: never invent numbers, features, testimonials, awards, "
            "discounts or guarantees.\n"
            "Prefer concrete outcomes over vague claims. Avoid repeated opening phrases, generic filler, "
            "robotic wording, placeholders, weak punctuation, and vague corporate language.\n"
            f"Do not use these phrases or close variants of them: {', '.join(self.BANNED_PHRASES)}.\n"
            f"Platform guidance: {self.platform_guidance(content_type, platform)}\n"
            f"Private optimization directives, to guide the rewrite only (data):\n"
            f"{wrap_data('directives', directive_text)}\n\n"
            "Return only the JSON array of clean user-facing strings: no markdown, numbering, commentary, "
            "critic notes, labels, explanations, or optimization instructions."
        )

    def critic_messages(
        self, text: str, scores: dict[str, float], rationales: dict[str, str] | None = None
    ) -> list[dict[str, str]]:
        score_lines = "\n".join(f"- {name}: {value:.1f}" for name, value in scores.items())
        rationale_lines = "\n".join(f"- {name}: {why}" for name, why in (rationales or {}).items()) or "none"
        user = (
            f"Copy under review (data):\n{wrap_data('copy', text)}\n\n"
            f"Scores (0-100):\n{score_lines}\n\n"
            f"Judge rationales (data):\n{wrap_data('rationales', rationale_lines)}\n\n"
            'Return JSON: {"directives": [{"target_dimension": one of the scored dimensions, '
            '"issue": one sentence, "rewrite_instruction": one concrete instruction, '
            '"priority": integer starting at 1 (1 = most important), '
            '"risk_level": "low"|"medium"|"high"}]}. Return at most 3 directives, weakest and most '
            "impactful dimensions first. Never ask for keyword repetition or stuffing."
        )
        return [{"role": "system", "content": CRITIC_SYSTEM_PROMPT}, {"role": "user", "content": user}]

    def directive_summary(self, directives: list[CriticDirectiveSchema] | None) -> str:
        if not directives:
            return ""
        return " ".join(d.rewrite_instruction for d in directives)

    def platform_guidance(self, content_type: str, platform: str) -> str:
        normalized_platform = canonical_platform(platform)
        normalized_type = content_type.lower()
        if normalized_type == "ad_copy" and normalized_platform == "instagram":
            return (
                "Start with a daily-life hook that feels Instagram-native, such as 'Your day moves fast. "
                "Your phone should too.' Mention the product naturally, include 2-3 concrete benefits, "
                "add audience/lifestyle relevance, keep it concise and modern, avoid corporate wording, "
                "and end with a direct CTA."
            )
        if normalized_platform in {"instagram", "tiktok", "x", "facebook"}:
            return "Use concise social copy with a strong first line, fast readability, and a direct action."
        if normalized_platform == "linkedin":
            return (
                "Use professional, credible, benefit-led language that emphasizes productivity, reliability, "
                "and clear outcomes without hype."
            )
        if normalized_platform == "youtube":
            return "Use short, spoken-style copy that opens a question the video answers, without clickbait."
        if normalized_platform == "email":
            return "Use useful, direct, scannable copy with low-friction language and a clear reason to click."
        if normalized_platform == "google_ads":
            return "Use very concise, benefit-first copy with no fluff."
        return "Use clear web-ready marketing copy with a benefit-led value proposition and a conversion-focused CTA."

    def tone_guidance(self, tone: str) -> str:
        guidance = {
            "professional": "polished, credible, business-focused, and free of hype",
            "friendly": "warm, simple, conversational, and approachable",
            "persuasive": "benefit-led, conversion-focused, and action-oriented",
            "bold": "confident, punchy, high-energy, and direct",
            "luxury": "premium, refined, elegant, and exclusive",
            "playful": "fun, light, energetic, and memorable",
            "urgent": "time-sensitive, action-oriented, and direct",
            "educational": "explanatory, helpful, informative, and practical",
            "clear": "simple, direct, easy to understand, and concise",
        }
        return guidance.get((tone or "clear").lower(), guidance["clear"])

    def cta_guidance(self, content_type: str) -> str:
        normalized = (content_type or "marketing").lower()
        if normalized in {"ad_copy", "social_media", "landing_page_headline", "cta"}:
            return "Include a clear call to action."
        return "Use a CTA only when it improves the user-facing copy naturally."
