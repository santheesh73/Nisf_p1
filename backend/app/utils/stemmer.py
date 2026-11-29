"""A tiny, dependency-free suffix stemmer (good enough for matching marketing vocabulary)."""

import re
from functools import lru_cache

_SUFFIXES = (
    ("ational", "ate"), ("izations", "ize"), ("ization", "ize"), ("fulness", "ful"), ("iveness", "ive"),
    ("ies", "y"), ("sses", "ss"), ("ings", ""), ("ing", ""), ("edly", ""), ("ed", ""), ("ly", ""),
    ("ers", ""), ("er", ""), ("est", ""), ("es", ""), ("s", ""),
)  # fmt: skip
_TOKEN = re.compile(r"(?:[^\W_]|')+")
_MIN_STEM = 3


@lru_cache(maxsize=8192)
def stem(word: str) -> str:
    """Strip one common suffix, keeping at least 3 characters. Idempotent for already-stemmed words."""
    word = word.lower().strip("'")
    if word.endswith("'s"):
        word = word[:-2]
    for suffix, replacement in _SUFFIXES:
        if word.endswith(suffix) and len(word) - len(suffix) >= _MIN_STEM:
            word = word[: -len(suffix)] + replacement
            break
    # collapse a trailing doubled consonant left by -ing/-ed ("running" -> "run")
    if len(word) > 3 and word[-1] == word[-2] and word[-1] not in "aeiouls":
        word = word[:-1]
    # drop a silent trailing "e" so "boost"/"boosted"/"boosting" and "scale"/"scaling" agree
    if len(word) > 4 and word.endswith("e"):
        word = word[:-1]
    return word


def stems(text: str) -> list[str]:
    return [stem(token) for token in _TOKEN.findall(text.lower())]
