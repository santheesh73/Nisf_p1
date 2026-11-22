from app.utils.stemmer import stem
from app.utils.text_utils import clamp, words

NEUTRAL_NO_TERMS = 72.0
BASE = 55.0
FULL_COVERAGE_CREDIT = 35.0
REPEAT_CREDIT = 1.5
REPEAT_CAP = 2
STUFFING_DENSITY = 0.15
STUFFING_PENALTY_PER_POINT = 120.0


class BrandFitScorer:
    """Share of brand terms present (word-boundary, stem-aware), with capped repeat credit."""

    def score(self, text: str, tone: str = "clear", brand_terms: list[str] | None = None, **kwargs: object) -> float:
        terms = [term for term in (brand_terms or []) if term.strip()]
        if not terms:
            return NEUTRAL_NO_TERMS
        tokens = words(text)
        if not tokens:
            return 0.0
        text_stems = [stem(token) for token in tokens]
        present = 0
        extra = 0
        mention_tokens = 0
        for term in terms:
            term_stems = [stem(part) for part in words(term)]
            if not term_stems:
                continue
            hits = self._count_phrase(text_stems, term_stems)
            if hits:
                present += 1
                extra += min(hits - 1, REPEAT_CAP)
                mention_tokens += hits * len(term_stems)
        coverage = present / len(terms)
        score = BASE + FULL_COVERAGE_CREDIT * coverage + REPEAT_CREDIT * extra
        density = mention_tokens / len(tokens)
        if density > STUFFING_DENSITY:
            score -= (density - STUFFING_DENSITY) * STUFFING_PENALTY_PER_POINT
        return clamp(score)

    @staticmethod
    def _count_phrase(text_stems: list[str], phrase: list[str]) -> int:
        size = len(phrase)
        return sum(text_stems[i : i + size] == phrase for i in range(len(text_stems) - size + 1))
