"""Boolean/count detectors that flag low-quality copy."""

import re
from app.utils.text_quality.patterns import (
    AWKWARD_PHRASES,
    CONCRETE_BENEFIT_TERMS,
    CTA_PATTERNS,
    INTERNAL_NOTE_PATTERNS,
    PLACEHOLDER_PATTERNS,
    PRODUCT_TERMS,
)


def has_internal_notes(text: str) -> bool:
    lowered = text or ""
    return any(
        re.search(pattern, lowered, flags=re.IGNORECASE) for pattern in INTERNAL_NOTE_PATTERNS
    ) or bool(
        re.search(r"\[(?:critic|note|optimization|directive)[^\]]*\]", lowered, flags=re.IGNORECASE)
    )


def has_placeholder_text(text: str) -> bool:
    return any(
        re.search(pattern, text or "", flags=re.IGNORECASE) for pattern in PLACEHOLDER_PATTERNS
    )


def repeated_phrase_count(text: str) -> int:
    tokens = re.findall(r"[a-z0-9'-]+", (text or "").lower())
    repeats = 0
    for size in (2, 3, 4):
        seen: set[tuple[str, ...]] = set()
        repeated: set[tuple[str, ...]] = set()
        for index in range(0, max(0, len(tokens) - size + 1)):
            gram = tuple(tokens[index : index + size])
            if gram in seen:
                repeated.add(gram)
            seen.add(gram)
        repeats += len(repeated)
    return repeats


def has_repeated_phrases(text: str) -> bool:
    return repeated_phrase_count(text) > 0


def awkward_phrase_hits(text: str) -> int:
    lowered = (text or "").lower()
    return sum(1 for phrase in AWKWARD_PHRASES if phrase in lowered)


def has_awkward_phrases(text: str) -> bool:
    return awkward_phrase_hits(text) > 0


def has_broken_sentence_structure(text: str) -> bool:
    lowered = (text or "").lower()
    patterns = [
        r"\bshould\s+too\s+with\b",
        r"\bexperience\s+should\s+too\b",
        r"\bwith\s+our\s+an\b",
        r"\bwith\s+a\s+ai-powered\b",
        r"\bwith\s+ai-powered\s+smartphone\b",
        r"\bready\s+to\s+discover\s+the\s+upgrade\s+that\s+helps\s+you\b",
        r"\b\w+\s+days\s+move\s+fast\b",
        r"\bfeel\s+smoother\s+work\b",
    ]
    return any(re.search(pattern, lowered, flags=re.IGNORECASE) for pattern in patterns)


def has_unclear_cta(text: str) -> bool:
    lowered = (text or "").lower()
    if any(re.search(pattern, lowered, flags=re.IGNORECASE) for pattern in CTA_PATTERNS):
        return False
    return True


def has_product_or_service(text: str, brand_terms: list[str] | None = None) -> bool:
    lowered = (text or "").lower()
    if any(term.strip().lower() in lowered for term in brand_terms or [] if term.strip()):
        return True
    tokens = set(re.findall(r"[a-z0-9'-]+", lowered))
    return bool(tokens.intersection(PRODUCT_TERMS))


def has_concrete_benefit(text: str) -> bool:
    lowered = (text or "").lower()
    tokens = set(re.findall(r"[a-z0-9'-]+", lowered))
    return bool(tokens.intersection(CONCRETE_BENEFIT_TERMS))


def _has_obvious_article_gap(text: str) -> bool:
    return bool(re.search(r"\bwith\s+AI-powered\s+smartphone\b", text or ""))


def _missing_brand_terms(text: str, brand_terms: list[str] | None) -> list[str]:
    lowered = (text or "").lower()
    missing = []
    for term in brand_terms or []:
        clean_term = term.strip().lower()
        if clean_term and clean_term not in lowered:
            missing.append(term)
    return missing
