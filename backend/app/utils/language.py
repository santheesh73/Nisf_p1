"""Cheap, dependency-free check for whether copy is English.

Used to keep the English-only parts of NISF (the offline template provider and the heuristic scorers)
honest: non-English copy is either rejected with a clear message or scored with an explicit warning.
"""

import re

_LETTER = re.compile(r"[^\W\d_]")
_WORD = re.compile(r"[^\W\d_]+(?:'[^\W\d_]+)?")

ENGLISH_MARKERS = frozenset(
    [
        "the",
        "and",
        "for",
        "with",
        "your",
        "you",
        "our",
        "to",
        "of",
        "in",
        "on",
        "is",
        "are",
        "a",
        "an",
        "it",
        "this",
        "that",
        "get",
        "try",
        "now",
        "today",
        "new",
        "more",
        "from",
        "by",
        "at",
        "be",
        "can",
        "will",
        "we",
        "us",
        "my",
        "all",
        "make",
        "how",
        "what",
        "who",
    ]
)
FOREIGN_MARKERS = frozenset(
    # French, Spanish, Portuguese, German, Italian, Dutch function words that are not English words.
    [
        "le",
        "la",
        "les",
        "des",
        "du",
        "et",
        "votre",
        "vos",
        "pour",
        "avec",
        "une",
        "est",
        "sont",
        "nous",
        "dans",
        "sur",
        "maintenant",
        "el",
        "los",
        "las",
        "y",
        "para",
        "con",
        "una",
        "es",
        "por",
        "nuestro",
        "su",
        "ahora",
        "o",
        "os",
        "uma",
        "com",
        "não",
        "você",
        "seu",
        "sua",
        "der",
        "die",
        "das",
        "und",
        "mit",
        "ist",
        "sind",
        "für",
        "ein",
        "eine",
        "jetzt",
        "nicht",
        "il",
        "gli",
        "e",
        "per",
        "con",
        "della",
        "sono",
        "questo",
        "het",
        "een",
        "en",
        "voor",
        "met",
        "niet",
    ]
)
NON_LATIN_THRESHOLD = 0.3


def is_probably_english(text: str) -> bool:
    letters = _LETTER.findall(text or "")
    if not letters:
        return True  # nothing to judge (numbers/emoji only)
    non_ascii = sum(not ch.isascii() for ch in letters) / len(letters)
    if non_ascii > NON_LATIN_THRESHOLD:
        return False  # Arabic, CJK, Cyrillic, Devanagari, ...
    words = [w.lower() for w in _WORD.findall(text)]
    english = sum(w in ENGLISH_MARKERS for w in words)
    foreign = sum(w in FOREIGN_MARKERS for w in words)
    return not (foreign >= 2 and foreign > english)


ENGLISH_ONLY_WARNING = (
    "Heuristic scores are calibrated for English; this copy looks non-English, so treat them as rough. "
    "Configure an LLM provider for multilingual judging."
)
