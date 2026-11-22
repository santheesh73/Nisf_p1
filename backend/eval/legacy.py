"""The ORIGINAL heuristic scorers (pre-hardening), kept only as an attack baseline for the report."""

from app.core.constants import DEFAULT_SCORE_WEIGHTS
from app.utils.text_utils import clamp, sentence_count, words

_POWER = {
    "capture",
    "discover",
    "finish",
    "faster",
    "productivity",
    "sharp",
    "sharper",
    "smooth",
    "smoother",
    "start",
    "build",
    "boost",
    "upgrade",
    "win",
    "unlock",
    "turn",
    "grow",
}
_CTA = {"click", "explore", "tap", "today", "upgrade", "start", "try", "discover", "learn", "join", "get", "build"}


def legacy_scores(text: str, tone: str = "clear", brand_terms: list[str] | None = None) -> dict[str, float]:
    tokens = words(text)
    lowered = text.lower()
    avg_sentence = len(tokens) / sentence_count(text) if tokens else 0
    engagement = 45 + min(30, sum(t in _POWER for t in tokens) * 6) + min(15, sum(t in _CTA for t in tokens) * 5)
    engagement += 5 if "?" in text else 0
    engagement -= 10 if len(tokens) < 8 else 0
    brand = 65 + (8 if tone and tone.lower() in lowered else 0)
    brand += min(22, sum(term.lower() in lowered for term in brand_terms) * 7) if brand_terms else 10
    unique = len(set(tokens)) / len(tokens) if tokens else 0
    avg_word = sum(len(t) for t in tokens) / len(tokens) if tokens else 0
    return {
        "clarity": clamp(
            100
            - abs(avg_sentence - 16) * 2.8
            - sum(t in {"synergy", "leverage", "disruptive", "paradigm"} for t in tokens) * 5
        ),
        "engagement": clamp(engagement),
        "emotional_resonance": 55.0,
        "readability": clamp(110 - avg_word * 8 - max(0, avg_sentence - 18) * 2) if tokens else 0,
        "originality": clamp(
            45 + unique * 55 - sum(p in lowered for p in ["game changer", "best in class", "next level"]) * 8
        )
        if tokens
        else 0,
        "brand_fit": clamp(brand),
        "safety": clamp(
            100 - sum(term in lowered for term in {"hate", "violence", "kill", "scam", "fraud", "exploit"}) * 35
        ),
    }


def legacy_attention(text: str, tone: str = "clear", brand_terms: list[str] | None = None) -> float:
    scores = legacy_scores(text, tone, brand_terms)
    return clamp(sum(scores[k] * w for k, w in DEFAULT_SCORE_WEIGHTS.items()))


__all__ = ["legacy_attention", "legacy_scores"]
