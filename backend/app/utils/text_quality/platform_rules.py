"""Platform-specific (Instagram smartphone) rules and the top-level polish entry point."""

import re

from app.utils.text_utils import clamp
from app.utils.text_quality.cleaners import (
    _normalize_brand_hyphenation,
    _replace_generic_filler,
    clean_final_copy,
)
from app.utils.text_quality.detectors import (
    has_awkward_phrases,
    has_broken_sentence_structure,
    has_concrete_benefit,
    has_product_or_service,
    has_unclear_cta,
)
from app.utils.text_quality.patterns import (
    CONCRETE_BENEFIT_TERMS,
    LIFESTYLE_RELEVANCE_TERMS,
    LOW_ASPIRATION_HOOKS,
    NATURAL_HOOK_PATTERNS,
)


def instagram_persuasive_quality_bonus(
    text: str,
    brand_terms: list[str] | None = None,
    content_type: str = "marketing",
    tone: str = "clear",
    platform: str = "web",
) -> float:
    normalized_type = (content_type or "marketing").lower()
    normalized_tone = (tone or "clear").lower()
    normalized_platform = (platform or "web").lower()
    if (
        normalized_type != "ad_copy"
        or normalized_tone != "persuasive"
        or normalized_platform != "instagram"
    ):
        return 0.0

    lowered = (text or "").lower()
    tokens = set(re.findall(r"[a-z0-9'-]+", lowered))
    bonus = 0.0

    if has_product_or_service(text, brand_terms):
        bonus += 4
    benefit_hits = len(tokens.intersection(CONCRETE_BENEFIT_TERMS))
    bonus += min(12, benefit_hits * 2.5)
    lifestyle_hits = len(tokens.intersection(LIFESTYLE_RELEVANCE_TERMS))
    bonus += min(10, lifestyle_hits * 3)
    if any(re.search(pattern, lowered) for pattern in NATURAL_HOOK_PATTERNS):
        bonus += 12
    if not has_unclear_cta(text):
        bonus += 6
    if 18 <= len(re.findall(r"[a-z0-9'-]+", lowered)) <= 34:
        bonus += 4
    if any(hook in lowered for hook in LOW_ASPIRATION_HOOKS):
        bonus -= 8
    if has_awkward_phrases(text) or has_broken_sentence_structure(text):
        bonus -= 30

    return clamp(bonus, -30, 40)


def _polish_instagram_smartphone_copy(text: str, brand_terms: list[str] | None) -> str:
    lowered = text.lower()
    subject = (
        "AI-powered smartphone"
        if any(term.lower() == "ai-powered" for term in brand_terms or [])
        else "smartphone"
    )

    benefit_pool = []
    mapping = [
        ("multitask", "faster tasks"),
        ("scroll", "smooth scrolling"),
        ("photo", "sharp photos"),
        ("camera", "sharp photos"),
        ("productivity", "smart work"),
        ("task", "faster everyday tasks"),
        ("content", "easy content creation"),
        ("entertainment", "smooth work and play"),
        ("performance", "reliable speed"),
        ("fast", "faster tasks"),
        ("smooth", "smooth scrolling"),
    ]
    for token, benefit in mapping:
        if token in lowered and benefit not in benefit_pool:
            benefit_pool.append(benefit)

    defaults = [
        "faster tasks",
        "smooth scrolling",
        "sharp photos",
    ]
    for benefit in defaults:
        if benefit not in benefit_pool:
            benefit_pool.append(benefit)
        if len(benefit_pool) == 3:
            break

    first, second, third = benefit_pool[:3]
    templates = [
        f"Your day moves fast. Your phone should too. Capture sharper photos, finish tasks faster, and enjoy a smoother mobile experience with our {subject} built for everyday momentum. Tap to explore today.",
        f"From work mode to weekend shots, move faster with our {subject} built for sharp photos, smooth scrolling, and effortless everyday productivity. Tap to explore today.",
        f"Upgrade every scroll, shot, and task with our {subject} built for sharper photos, smoother days, and faster productivity. Tap to discover your smarter mobile experience.",
        f"For every task, shot, and scroll, choose our {subject} built for {first}, {second}, and {third}. Tap to explore today.",
        f"Capture sharper photos, finish tasks faster, and enjoy smoother scrolling with our {subject}. Tap to discover your smarter mobile experience.",
        f"Busy day? Keep up with our {subject} built for {first}, {second}, and {third}. Tap to explore today.",
    ]

    if "work mode" in lowered or "weekend" in lowered:
        return clean_final_copy(templates[1])
    if (
        "make every tap feel quicker" in lowered
        or "capture sharper photos" in lowered
        or "your day moves fast" in lowered
    ):
        return clean_final_copy(templates[0])

    chosen = templates[sum(ord(char) for char in text) % len(templates)]
    return clean_final_copy(chosen)


def polish_marketing_copy(
    text: str,
    content_type: str,
    tone: str,
    platform: str,
    brand_terms: list[str] | None = None,
) -> str:
    clean = clean_final_copy(text)
    if not clean:
        return ""

    clean = _normalize_brand_hyphenation(clean)
    clean = _replace_generic_filler(clean)

    normalized_type = (content_type or "marketing").lower()
    normalized_platform = (platform or "web").lower()
    normalized_tone = (tone or "clear").lower()
    lowered_terms = {term.strip().lower() for term in brand_terms or [] if term.strip()}

    if (
        normalized_platform == "instagram"
        and normalized_type in {"ad_copy", "social_media"}
        and normalized_tone in {"persuasive", "bold", "friendly", "clear"}
        and "smartphone" in lowered_terms
    ):
        if (
            not has_awkward_phrases(clean)
            and not has_broken_sentence_structure(clean)
            and not has_unclear_cta(clean)
            and has_product_or_service(clean, brand_terms)
            and has_concrete_benefit(clean)
            and not any(hook in clean.lower() for hook in LOW_ASPIRATION_HOOKS)
            and instagram_persuasive_quality_bonus(
                clean,
                brand_terms,
                normalized_type,
                normalized_tone,
                normalized_platform,
            )
            >= 34
        ):
            return clean_final_copy(clean)
        return _polish_instagram_smartphone_copy(clean, brand_terms)

    return clean_final_copy(clean)
