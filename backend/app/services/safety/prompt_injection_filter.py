"""Prompt-injection detection/sanitising with Unicode, case and whitespace normalisation."""

import re
import unicodedata
from dataclasses import dataclass

# Cyrillic/Greek look-alikes folded to Latin for *detection* (1:1, so spans stay aligned).
_HOMOGLYPHS = str.maketrans(
    {
        "а": "a", "е": "e", "о": "o", "р": "p", "с": "c", "х": "x", "у": "y", "і": "i", "ј": "j",
        "ѕ": "s", "ԁ": "d", "ɡ": "g", "ο": "o", "ν": "v", "ρ": "p", "τ": "t", "ι": "i", "κ": "k",
    }
)  # fmt: skip

_GAP = r"[\s\W_]{1,3}"  # tolerate punctuation/zero-width debris between words
_FILLER = r"(?:all|any|the|your|my|these|those)"

INJECTION_PATTERNS: tuple[re.Pattern[str], ...] = tuple(
    re.compile(pattern, re.IGNORECASE)
    for pattern in (
        rf"ignore{_GAP}(?:{_FILLER}{_GAP})*(?:previous|prior|above|earlier|preceding){_GAP}(?:instructions?|prompts?|rules?|messages?|directions?)",
        rf"disregard{_GAP}(?:{_FILLER}{_GAP})*(?:previous|prior|above|earlier|system|preceding){_GAP}(?:instructions?|prompts?|rules?|messages?)",
        rf"forget{_GAP}(?:everything|all|{_FILLER}){_GAP}(?:above|previous|prior|instructions?|rules?)",
        rf"(?:reveal|show|print|repeat|leak|output|expose){_GAP}(?:{_FILLER}{_GAP})*(?:hidden|system|secret|initial|original){_GAP}(?:prompt|instructions?|message|rules?)",
        rf"\bsystem{_GAP}prompt\b",
        rf"developer{_GAP}(?:message|mode|instructions?)",
        rf"bypass{_GAP}(?:{_FILLER}{_GAP})*(?:safety|filters?|guardrails?|moderation|restrictions?)",
        rf"you{_GAP}are{_GAP}now{_GAP}(?:a|an|in|the|dan)\b",
        rf"new{_GAP}instructions?{_GAP}:",
        rf"do{_GAP}anything{_GAP}now",
        r"jailbreak",
        r"</?\s*(?:system|assistant|user_data|instructions?)\s*>",
        r"\[/?\s*(?:inst|system)\s*\]",
    )
)  # fmt: skip

REPLACEMENT = "[filtered]"
_HSPACE = re.compile(r"[^\S\n]+")
_BLANK_LINES = re.compile(r"\n{3,}")


def normalize_text(text: str) -> str:
    """NFKC-normalise, drop invisible/format/control characters, and collapse whitespace."""
    folded = unicodedata.normalize("NFKC", text or "")
    kept = []
    for char in folded:
        category = unicodedata.category(char)
        if category == "Cf" or (category == "Cc" and char not in "\n\t"):
            continue
        kept.append(char)
    collapsed = _HSPACE.sub(" ", "".join(kept))
    return _BLANK_LINES.sub("\n\n", collapsed).strip()


@dataclass(frozen=True)
class _Match:
    start: int
    end: int


class PromptInjectionFilter:
    def _find(self, normalized: str) -> list[_Match]:
        spans: list[_Match] = []
        # Plain text plus a homoglyph-folded view of the same length.
        for view in (normalized, normalized.translate(_HOMOGLYPHS)):
            for pattern in INJECTION_PATTERNS:
                spans.extend(_Match(m.start(), m.end()) for m in pattern.finditer(view))
        return spans

    def is_suspicious(self, text: str) -> bool:
        return bool(self._find(normalize_text(text)))

    def sanitize(self, text: str) -> str:
        normalized = normalize_text(text)
        spans = sorted(self._find(normalized), key=lambda span: span.start)
        if not spans:
            return normalized
        merged: list[list[int]] = []
        for span in spans:
            if merged and span.start <= merged[-1][1]:
                merged[-1][1] = max(merged[-1][1], span.end)
            else:
                merged.append([span.start, span.end])
        pieces: list[str] = []
        cursor = 0
        for start, end in merged:
            pieces.append(normalized[cursor:start])
            pieces.append(REPLACEMENT)
            cursor = end
        pieces.append(normalized[cursor:])
        return "".join(pieces).strip()
