import re

from app.services.scoring.lexicons import JARGON_STEMS
from app.utils.stemmer import stem
from app.utils.text_utils import clamp, sentence_count, words

IDEAL_SENTENCE_WORDS = 14
SENTENCE_TOLERANCE = 4
FILLER = re.compile(r"\b(?:very|really|just|basically|actually|literally|in order to)\b", re.IGNORECASE)


class ClarityScorer:
    def score(self, text: str, **kwargs: object) -> float:
        tokens = words(text)
        if not tokens:
            return 0.0
        avg_sentence = len(tokens) / sentence_count(text)
        length_score = 100 - max(0.0, abs(avg_sentence - IDEAL_SENTENCE_WORDS) - SENTENCE_TOLERANCE) * 3.5
        jargon = len({stem(token) for token in tokens} & JARGON_STEMS)
        filler = len(FILLER.findall(text))
        shouting = 8 if text.count("!") > 2 else 0
        letters = [c for c in text if c.isalpha()]
        caps = 8 if letters and sum(c.isupper() for c in letters) / len(letters) > 0.5 and len(letters) > 12 else 0
        return clamp(length_score - jargon * 6 - filler * 3 - shouting - caps)
