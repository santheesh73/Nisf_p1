import re
from collections import Counter

from app.services.scoring.lexicons import CTA_STEMS, POWER_STEMS, STOPWORDS
from app.utils.stemmer import stem
from app.utils.text_utils import clamp, words

# Credit per distinct power word, then diminishing credit for repeats; density past the
# threshold is treated as keyword stuffing and penalised.
POWER_FIRST_CREDIT = 6.0
POWER_REPEAT_CREDIT = 0.75
POWER_REPEAT_CAP = 2
POWER_MAX_CREDIT = 28.0
CTA_FIRST_CREDIT = 5.0
CTA_MAX_CREDIT = 15.0
STUFFING_DENSITY = 0.18
STUFFING_PENALTY_PER_POINT = 140.0
REPEAT_TOKEN_LIMIT = 3


class EngagementScorer:
    def score(self, text: str, **kwargs: object) -> float:
        tokens = words(text)
        if not tokens:
            return 0.0
        stems = [stem(token) for token in tokens]
        power_counts = Counter(s for s in stems if s in POWER_STEMS)
        cta_counts = Counter(s for s in stems if s in CTA_STEMS)

        power_credit = sum(
            POWER_FIRST_CREDIT + POWER_REPEAT_CREDIT * min(count - 1, POWER_REPEAT_CAP)
            for count in power_counts.values()
        )
        cta_credit = CTA_FIRST_CREDIT * len(cta_counts)
        score = 45 + min(POWER_MAX_CREDIT, power_credit) + min(CTA_MAX_CREDIT, cta_credit)

        if "?" in text:
            score += 5
        if re.search(r"\d", text):
            score += 3  # concrete figures read as specific
        if len(tokens) < 8:
            score -= 10

        score -= self.stuffing_penalty(tokens, stems, sum(power_counts.values()))
        return clamp(score)

    @staticmethod
    def stuffing_penalty(tokens: list[str], stems: list[str], power_hits: int) -> float:
        penalty = 0.0
        density = power_hits / len(tokens)
        if density > STUFFING_DENSITY:
            penalty += (density - STUFFING_DENSITY) * STUFFING_PENALTY_PER_POINT
        content = Counter(s for s, t in zip(stems, tokens, strict=True) if t not in STOPWORDS)
        if content:
            top = content.most_common(1)[0][1]
            if top > REPEAT_TOKEN_LIMIT:
                penalty += (top - REPEAT_TOKEN_LIMIT) * 6
        return min(60.0, penalty)
