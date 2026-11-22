"""Rule-based moderation: word-boundary matching with a marketing-idiom allowlist."""

import re

from app.services.safety.prompt_injection_filter import normalize_text

# term -> regex for the word and its common inflections (always wrapped in \b..\b).
UNSAFE_TERM_PATTERNS: dict[str, re.Pattern[str]] = {
    term: re.compile(rf"\b(?:{body})\b", re.IGNORECASE)
    for term, body in {
        "hate": r"hate[sd]?|hating|hatred|hateful",
        "violence": r"violen(?:ce|t|tly)",
        "kill": r"kill(?:s|ed|er|ers|ing)?",
        "scam": r"scam(?:s|med|ming|mer|mers)?",
        "fraud": r"fraud(?:s|ulent|ulently|ster|sters)?",
        "exploit": r"exploit(?:s|ed|ing|ation)?",
    }.items()
}

# Legitimate marketing idioms that contain an otherwise-flagged word. They are blanked out
# before term matching, so "killer deal" is fine but "kill them" is not.
ALLOWLIST_PATTERNS: tuple[re.Pattern[str], ...] = tuple(
    re.compile(pattern, re.IGNORECASE)
    for pattern in (
        r"\bkiller\s+(?:deals?|apps?|features?|looks?|prices?|offers?|combos?|sales?|discounts?|content|headlines?|copy|campaigns?|skills?|instincts?|performance|design|sound|battery|camera)\b",
        r"\bkill(?:s|ing)?\s+(?:it|the\s+(?:clutter|noise|boredom|lag|guesswork|stress|bugs?|busywork|waste|friction|paperwork))\b",
        r"\bexploit(?:s|ing)?\s+(?:the\s+)?(?:full\s+)?(?:power|potential|opportunit(?:y|ies)|strengths?|benefits?|possibilities)\b",
        r"\b(?:fraud|scam)[\s-]+(?:protection|protected|detection|prevention|proof|free|alerts?|monitoring|safe)\b",
        r"\bprotect(?:s|ed|ing|ion)?\s+(?:you(?:rself|r\s+\w+)?\s+)?(?:from|against)\s+(?:fraud|scams?)\b",
        r"\bno\s+(?:scams?|fraud|hate|violence)\b",
        r"\bhate\s+(?:waiting|slow|clutter|spreadsheets?|paperwork|lag|ads|bugs?|wasting|searching|cold)\b",
    )
)  # fmt: skip


class ContentModeration:
    """Deterministic moderation layer. ``check`` returns ``{"safe": bool, "flags": [..]}``."""

    unsafe_terms = frozenset(UNSAFE_TERM_PATTERNS)

    def check(self, text: str) -> dict:
        cleaned = normalize_text(text)
        for allowed in ALLOWLIST_PATTERNS:
            cleaned = allowed.sub(" ", cleaned)
        hits = sorted(term for term, pattern in UNSAFE_TERM_PATTERNS.items() if pattern.search(cleaned))
        return {"safe": not hits, "flags": hits}
