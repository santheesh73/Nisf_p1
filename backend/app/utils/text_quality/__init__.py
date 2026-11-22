"""Text-quality helpers (cleaning, detection, penalties, platform rules)."""

from app.utils.text_quality.cleaners import clean_final_copy
from app.utils.text_quality.detectors import (
    has_internal_notes,
    has_placeholder_text,
    repeated_phrase_count,
    has_repeated_phrases,
    awkward_phrase_hits,
    has_awkward_phrases,
    has_broken_sentence_structure,
    has_unclear_cta,
    has_product_or_service,
    has_concrete_benefit,
)
from app.utils.text_quality.penalties import (
    quality_penalty,
    is_dirty_final_copy,
    passes_minimum_naturalness,
)
from app.utils.text_quality.platform_rules import (
    polish_marketing_copy,
    instagram_persuasive_quality_bonus,
)

__all__ = [
    "clean_final_copy",
    "polish_marketing_copy",
    "has_internal_notes",
    "has_placeholder_text",
    "repeated_phrase_count",
    "has_repeated_phrases",
    "quality_penalty",
    "is_dirty_final_copy",
    "awkward_phrase_hits",
    "has_awkward_phrases",
    "has_broken_sentence_structure",
    "has_unclear_cta",
    "has_product_or_service",
    "has_concrete_benefit",
    "passes_minimum_naturalness",
    "instagram_persuasive_quality_bonus",
]
