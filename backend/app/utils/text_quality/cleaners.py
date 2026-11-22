"""Functions that clean and normalise generated copy."""

import re
from app.utils.text_quality.patterns import PLACEHOLDER_PATTERNS


def clean_final_copy(text: str) -> str:
    clean = " ".join((text or "").split())
    if not clean:
        return ""

    clean = _remove_bracketed_internal_notes(clean)
    clean = _remove_internal_labels_and_tails(clean)
    clean = _remove_placeholder_text(clean)
    clean = _fix_common_grammar(clean)
    clean = _remove_known_repeated_phrases(clean)
    clean = _replace_generic_filler(clean)
    clean = _normalize_punctuation(clean)
    clean = _remove_duplicate_clauses(clean)
    clean = _remove_duplicate_sentences(clean)
    clean = _remove_repeated_opening_phrases(clean)
    clean = _remove_trailing_fragments(clean)
    clean = _ensure_clean_ending(clean)
    return _normalize_brand_hyphenation(clean)


def _remove_bracketed_internal_notes(text: str) -> str:
    return re.sub(
        r"\s*\[(?:critic|note|optimization|directive)[^\]]*\]\s*", " ", text, flags=re.IGNORECASE
    )


def _remove_internal_labels_and_tails(text: str) -> str:
    clean = text
    tail_labels = [
        "refined focus",
        "optimization note",
        "critic note",
        "rewrite instruction",
        "directive",
        "final answer",
        "user-facing copy",
        "marketing copy",
        "here is the improved version",
    ]
    for label in tail_labels:
        clean = re.sub(rf"\s*{label}\s*:.*$", "", clean, flags=re.IGNORECASE)

    removals = [
        r"based\s+on\s+critic\s+feedback",
        r"critic\s+feedback",
        r"improve\s+engagement",
        r"while\s+preserving\s+the\s+core\s+offer",
        r"preserv(?:e|ing)\s+the\s+core\s+offer",
        r"as\s+an\s+ai",
    ]
    for pattern in removals:
        clean = re.sub(pattern, "", clean, flags=re.IGNORECASE)
    return clean


def _remove_placeholder_text(text: str) -> str:
    clean = text
    for pattern in PLACEHOLDER_PATTERNS:
        clean = re.sub(pattern, "", clean, flags=re.IGNORECASE)
    return clean


def _fix_common_grammar(text: str) -> str:
    clean = re.sub(r"\bwith\s+AI-powered\s+smartphone\b", "with an AI-powered smartphone", text)
    clean = re.sub(r"\bwith\s+a\s+AI-powered\b", "with an AI-powered", clean, flags=re.IGNORECASE)
    clean = re.sub(r"\ban\s+smartphone\b", "a smartphone", clean, flags=re.IGNORECASE)
    clean = re.sub(
        r"\bof\s+mobile\s+experience\b", "of your mobile experience", clean, flags=re.IGNORECASE
    )
    clean = re.sub(
        r"\byoung\s+days\s+move\s+fast\b", "Your day moves fast", clean, flags=re.IGNORECASE
    )
    clean = re.sub(r"\bsmart\s+daily\s+help\b", "faster everyday tasks", clean, flags=re.IGNORECASE)
    clean = re.sub(
        r"\bstart\s+faster\s+every\s+day\b", "move faster every day", clean, flags=re.IGNORECASE
    )
    clean = re.sub(
        r"\byour\s+mobile\s+experience\s+should\s+too\s+with\s+our\s+",
        "your phone should too. Upgrade your mobile experience with our ",
        clean,
        flags=re.IGNORECASE,
    )
    clean = re.sub(
        r"\bready\s+to\s+discover\s+the\s+upgrade(?:\s+that\s+helps\s+you\s+move\s+faster\s+every\s+day)?\??",
        "Tap to explore today.",
        clean,
        flags=re.IGNORECASE,
    )
    return clean


def _remove_known_repeated_phrases(text: str) -> str:
    clean = text
    for phrase in ("Move faster", "take control", "discover it today"):
        pattern = re.compile(
            rf"({re.escape(phrase)})(.*?)(,\s*(?:and\s+)?{re.escape(phrase)})", re.IGNORECASE
        )
        while pattern.search(clean):
            clean = pattern.sub(r"\1\2", clean)
    return clean


def _normalize_punctuation(text: str) -> str:
    clean = re.sub(r"\s+([,.;:!?])", r"\1", text)
    clean = re.sub(r"([,;:])([^\s])", r"\1 \2", clean)
    clean = re.sub(r"\s*,\s*,+", ", ", clean)
    clean = re.sub(r"\.{2,}", ".", clean)
    clean = re.sub(r"\s*[-–—]\s*", " - ", clean)
    clean = re.sub(r"\s+-\s+", " - ", clean)
    clean = re.sub(r"\s{2,}", " ", clean)
    return clean.strip(" ,;:-")


def _normalize_brand_hyphenation(text: str) -> str:
    clean = re.sub(r"\bAI\s*-\s*powered\b", "AI-powered", text, flags=re.IGNORECASE)
    clean = re.sub(r"\bmobile\s*-\s*first\b", "mobile-first", clean, flags=re.IGNORECASE)
    return clean


def _replace_generic_filler(text: str) -> str:
    clean = text
    replacements = {
        r"revolutionize your (?:daily )?life": "make everyday tasks feel faster and easier",
        r"unlock your potential": "get more done every day",
        r"take it to the next level": "upgrade the way you work and create",
        r"cutting-edge": "advanced",
        r"game-changing": "worth the upgrade",
        r"innovative solution": "practical upgrade",
        r"smarter way to interact": "faster everyday use",
        r"create and innovate": "create with less friction",
        r"seamless experience": "smooth experience",
        r"empower your journey": "help you stay in control",
        r"transform your world": "improve your everyday routine",
    }
    for pattern, replacement in replacements.items():
        clean = re.sub(pattern, replacement, clean, flags=re.IGNORECASE)
    return clean


def _remove_duplicate_clauses(text: str) -> str:
    clauses = [clause.strip() for clause in re.split(r"\s*,\s*", text) if clause.strip()]
    if len(clauses) < 2:
        return text

    kept: list[str] = []
    seen_stems: set[str] = set()
    seen_tokens: set[str] = set()
    for clause in clauses:
        tokens = re.findall(r"[a-z0-9'-]+", clause.lower())
        meaningful = [
            token
            for token in tokens
            if token not in {"a", "an", "and", "or", "the", "to", "of", "your"}
        ]
        stem = " ".join(tokens[:3])
        short_stem = " ".join(tokens[:2])
        if (stem and stem in seen_stems) or (short_stem and short_stem in seen_stems):
            continue
        if meaningful and all(token in seen_tokens for token in meaningful):
            continue
        kept.append(clause)
        seen_tokens.update(meaningful)
        if stem:
            seen_stems.add(stem)
        if short_stem:
            seen_stems.add(short_stem)

    if not kept:
        return text
    return ", ".join(kept)


def _remove_duplicate_sentences(text: str) -> str:
    pieces = [piece.strip() for piece in re.split(r"(?<=[.!?])\s+", text) if piece.strip()]
    result: list[str] = []
    seen: set[str] = set()
    for piece in pieces:
        key = re.sub(r"[^a-z0-9]+", " ", piece.lower()).strip()
        if key and key not in seen:
            result.append(piece)
            seen.add(key)
    return " ".join(result)


def _remove_repeated_opening_phrases(text: str) -> str:
    sentences = [
        sentence.strip() for sentence in re.split(r"(?<=[.!?])\s+", text) if sentence.strip()
    ]
    if len(sentences) < 2:
        return text

    seen_phrases: set[str] = set()
    cleaned: list[str] = []
    for sentence in sentences:
        phrase = " ".join(re.findall(r"[a-z0-9'-]+", sentence.lower())[:3])
        if phrase and phrase in seen_phrases:
            continue
        cleaned.append(sentence)
        seen_phrases.add(phrase)
    return " ".join(cleaned)


def _remove_trailing_fragments(text: str) -> str:
    clean = text.strip()
    clean = re.sub(
        r"\s+(and|or|but|while|with|for|to|of|the|a|an)$", "", clean, flags=re.IGNORECASE
    )
    return clean.strip(" ,;:-")


def _ensure_clean_ending(text: str) -> str:
    clean = text.strip()
    if not clean:
        return ""
    if clean[-1] not in ".!?":
        clean += "."
    return clean
