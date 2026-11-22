"""Text-quality helpers (cleaning, detection, penalties, platform rules)."""

from app.utils.text_quality.cleaners import clean_final_copy
from app.utils.text_quality.detectors import (
    awkward_phrase_hits,
    has_awkward_phrases,
    has_broken_sentence_structure,
    has_concrete_benefit,
    has_internal_notes,
    has_placeholder_text,
    has_product_or_service,
    has_repeated_phrases,
    has_unclear_cta,
    repeated_phrase_count,
)
from app.utils.text_quality.penalties import (
    is_dirty_final_copy,
    passes_minimum_naturalness,
    quality_penalty,
)
from app.utils.text_quality.platform_rules import (
    instagram_persuasive_quality_bonus,
    polish_marketing_copy,
)

__all__ = [
    "awkward_phrase_hits",
    "clean_final_copy",
    "has_awkward_phrases",
    "has_broken_sentence_structure",
    "has_concrete_benefit",
    "has_internal_notes",
    "has_placeholder_text",
    "has_product_or_service",
    "has_repeated_phrases",
    "has_unclear_cta",
    "instagram_persuasive_quality_bonus",
    "is_dirty_final_copy",
    "passes_minimum_naturalness",
    "polish_marketing_copy",
    "quality_penalty",
    "repeated_phrase_count",
]
