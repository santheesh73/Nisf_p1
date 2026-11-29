"""Quality penalties and the naturalness gate built from the detectors."""

import re

from app.utils.text_quality.detectors import (
    _has_obvious_article_gap,
    _missing_brand_terms,
    awkward_phrase_hits,
    has_broken_sentence_structure,
    has_concrete_benefit,
    has_internal_notes,
    has_placeholder_text,
    has_product_or_service,
    has_unclear_cta,
    repeated_phrase_count,
)
from app.utils.text_quality.patterns import GENERIC_FILLER
from app.utils.text_utils import clamp


def quality_penalty(
    text: str,
    brand_terms: list[str] | None = None,
    content_type: str = "marketing",
    tone: str = "clear",
    platform: str = "web",
) -> float:
    penalty = 0.0
    lowered = (text or "").lower()
    words = re.findall(r"(?:[^\W_]|['-])+", lowered)
    normalized_type = (content_type or "marketing").lower()
    normalized_platform = (platform or "web").lower()
    normalized_tone = (tone or "clear").lower()

    if has_internal_notes(text):
        penalty += 45
    if has_placeholder_text(text):
        penalty += 40
    awkward_hits = awkward_phrase_hits(text)
    if awkward_hits:
        penalty += min(75, awkward_hits * 28)
    if has_broken_sentence_structure(text):
        penalty += 26
    if normalized_type in {"ad", "ad_copy", "social_media"} and has_unclear_cta(text):
        penalty += 18
    if (
        normalized_type in {"ad", "ad_copy", "social_media"}
        and normalized_platform == "instagram"
        and normalized_tone == "persuasive"
    ):
        if not has_product_or_service(text, brand_terms):
            penalty += 24
        if not has_concrete_benefit(text):
            penalty += 24
        if has_unclear_cta(text):
            penalty += 24
    if len(words) < 6:
        penalty += 20
    if repeated_phrase_count(text):
        penalty += min(30, repeated_phrase_count(text) * 8)
    if _has_obvious_article_gap(text):
        penalty += 10
    if any(filler in lowered for filler in GENERIC_FILLER) and len(words) < 16:
        penalty += 8

    missing_terms = _missing_brand_terms(text, brand_terms)
    if missing_terms:
        penalty += min(20, len(missing_terms) * 6)

    return clamp(penalty, 0, 100)


def is_dirty_final_copy(
    text: str,
    brand_terms: list[str] | None = None,
    content_type: str = "marketing",
    tone: str = "clear",
    platform: str = "web",
) -> bool:
    return quality_penalty(text, brand_terms, content_type, tone, platform) >= 35


def passes_minimum_naturalness(
    text: str,
    brand_terms: list[str] | None = None,
    content_type: str = "marketing",
    tone: str = "clear",
    platform: str = "web",
) -> bool:
    return not is_dirty_final_copy(text, brand_terms, content_type, tone, platform)
