"""Keyword-stuffing detection shared by the heuristic scorers.

Natural copy mixes power words with ordinary function words; stuffed copy strings them together or
repeats them. Three independent signals feed one penalty that ScoringService subtracts from every
dimension, so no single metric can be gamed in isolation.
"""

from collections import Counter

from app.services.scoring.lexicons import CTA_STEMS, POWER_STEMS, STOPWORDS
from app.utils.stemmer import stem
from app.utils.text_utils import words

KEYWORD_STEMS = POWER_STEMS | CTA_STEMS
RUN_FREE_LENGTH = 3  # "start building faster workflows" is normal; four in a row is a list
RUN_PENALTY_PER_WORD = 9.0
DENSITY_THRESHOLD = 0.28
DENSITY_PENALTY_PER_POINT = 160.0
REPEAT_FREE_COUNT = 3
REPEAT_PENALTY_PER_EXTRA = 6.0
FUNCTION_WORD_FLOOR = 0.12  # natural English is ~30-55% function words; telegraphic ad copy dips lower
FUNCTION_WORD_PENALTY_PER_POINT = 120.0
MIN_TOKENS_FOR_RATIO = 10
MAX_PENALTY = 60.0
DEAD_ZONE = 6.0  # tiny signals on short, telegraphic copy are noise, not stuffing


def stuffing_penalty(text: str, brand_terms: list[str] | None = None) -> float:
    tokens = words(text)
    if not tokens:
        return 0.0
    stems = [stem(token) for token in tokens]
    penalty = 0.0

    run = 0
    for item in [*stems, ""]:
        if item in KEYWORD_STEMS:
            run += 1
            continue
        if run > RUN_FREE_LENGTH:
            penalty += (run - RUN_FREE_LENGTH) * RUN_PENALTY_PER_WORD
        run = 0

    keyword_density = sum(s in POWER_STEMS for s in stems) / len(stems)
    if len(tokens) >= MIN_TOKENS_FOR_RATIO and keyword_density > DENSITY_THRESHOLD:
        penalty += (keyword_density - DENSITY_THRESHOLD) * DENSITY_PENALTY_PER_POINT

    content = Counter(s for s, t in zip(stems, tokens, strict=True) if t not in STOPWORDS)
    if content:
        top = content.most_common(1)[0][1]
        if top > REPEAT_FREE_COUNT:
            penalty += (top - REPEAT_FREE_COUNT) * REPEAT_PENALTY_PER_EXTRA

    if len(tokens) >= MIN_TOKENS_FOR_RATIO:
        function_ratio = sum(t in STOPWORDS for t in tokens) / len(tokens)
        if function_ratio < FUNCTION_WORD_FLOOR:
            penalty += (FUNCTION_WORD_FLOOR - function_ratio) * FUNCTION_WORD_PENALTY_PER_POINT
    return min(MAX_PENALTY, max(0.0, penalty - DEAD_ZONE))
