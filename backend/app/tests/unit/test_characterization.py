"""Characterization tests: pin the pre-refactor behaviour of text_quality and the local provider.

The golden file was generated from the original monolithic implementations. Refactors of those
modules must not change any output captured here.
"""

import json
from pathlib import Path

import pytest

from app.providers.llm.local_provider import LocalLLMProvider
from app.utils import text_quality as tq

GOLDEN = json.loads((Path(__file__).parent / "golden" / "golden.json").read_text())

SIMPLE_FUNCS = [
    "clean_final_copy",
    "has_internal_notes",
    "has_placeholder_text",
    "repeated_phrase_count",
    "has_repeated_phrases",
    "awkward_phrase_hits",
    "has_awkward_phrases",
    "has_broken_sentence_structure",
    "has_unclear_cta",
    "has_concrete_benefit",
]


@pytest.mark.unit
@pytest.mark.parametrize("record", GOLDEN["text_quality"], ids=lambda r: r["text"][:30] or "empty")
def test_text_quality_matches_golden(record):
    text = record["text"]
    for name in SIMPLE_FUNCS:
        assert getattr(tq, name)(text) == record["simple"][name], name
    for entry in record["brand_only"]:
        assert tq.has_product_or_service(text, entry["brand"]) == entry["has_product_or_service"]
    for entry in record["ctx"]:
        content_type, tone, platform = entry["ctx"]
        brand = entry["brand"]
        assert tq.polish_marketing_copy(text, content_type, tone, platform, brand) == entry["polish"]
        assert tq.quality_penalty(text, brand, content_type, tone, platform) == entry["penalty"]
        assert tq.is_dirty_final_copy(text, brand, content_type, tone, platform) == entry["dirty"]
        assert tq.passes_minimum_naturalness(text, brand, content_type, tone, platform) == entry["natural"]
        assert (
            tq.instagram_persuasive_quality_bonus(text, brand, content_type, tone, platform) == entry["bonus"]
        )


@pytest.mark.unit
def test_local_provider_matches_golden():
    provider = LocalLLMProvider()
    for entry in GOLDEN["local_provider"]:
        variants = provider.generate_variants(
            entry["source"], entry["ct"], entry["tone"], entry["platform"], 4, entry["brand"], None
        )
        assert variants == entry["variants"], entry
