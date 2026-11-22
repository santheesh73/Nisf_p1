import itertools
import re
from collections import Counter

from app.services.scoring.lexicons import CLICHE_PATTERNS, STOPWORDS
from app.utils.stemmer import stem
from app.utils.text_utils import clamp, words

_CLICHES = tuple(re.compile(pattern, re.IGNORECASE) for pattern in CLICHE_PATTERNS)


class OriginalityScorer:
    def score(self, text: str, **kwargs: object) -> float:
        tokens = words(text)
        if not tokens:
            return 0.0
        content = [stem(t) for t in tokens if t not in STOPWORDS] or [stem(t) for t in tokens]
        unique_ratio = len(set(content)) / len(content)
        cliche_penalty = sum(bool(pattern.search(text)) for pattern in _CLICHES) * 8

        # Repetition: duplicated bigrams and one word dominating the copy both signal stuffing.
        bigrams = Counter(itertools.pairwise(content))
        repeated_bigrams = sum(count - 1 for count in bigrams.values() if count > 1)
        top_share = Counter(content).most_common(1)[0][1] / len(content)
        repetition_penalty = repeated_bigrams * 6 + max(0.0, top_share - 0.2) * 100

        specificity = 4 if re.search(r"\d", text) else 0
        return clamp(40 + unique_ratio * 55 + specificity - cliche_penalty - repetition_penalty)
