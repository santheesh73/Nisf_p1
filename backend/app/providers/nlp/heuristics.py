"""Clearly-labelled heuristic fallback for sentiment/emotion (used when transformers are unavailable)."""

from app.utils.stemmer import stem
from app.utils.text_utils import words

EMOTION_LABELS = ["joy", "anger", "fear", "sadness", "disgust", "surprise", "neutral"]


def _stems(*items: str) -> frozenset[str]:
    return frozenset(stem(item) for item in items)


POSITIVE = _stems(
    "boost", "smart", "clear", "faster", "confidence", "discover", "win", "growth", "love", "easy",
    "smooth", "sharp", "free", "save", "enjoy", "happy", "better", "best", "delight", "effortless",
)  # fmt: skip
NEGATIVE = _stems("risk", "fail", "slow", "confusing", "waste", "problem", "hard", "pain", "worry", "lose")
JOY = _stems("discover", "growth", "smart", "confidence", "win", "enjoy", "love", "delight", "happy", "celebrate")
SURPRISE = _stems("urgent", "limited", "now", "today", "new", "introducing", "reveal", "surprise")
FEAR = _stems("risk", "fear", "problem", "worry", "danger", "miss")


def _stem_set(text: str) -> list[str]:
    return [stem(token) for token in words(text)]


def heuristic_sentiment(text: str) -> dict:
    tokens = _stem_set(text)
    pos = sum(token in POSITIVE for token in tokens)
    neg = sum(token in NEGATIVE for token in tokens)
    if pos > neg:
        return {"label": "positive", "confidence": round(min(0.95, 0.55 + pos * 0.08), 3), "engine": "heuristic"}
    if neg > pos:
        return {"label": "negative", "confidence": round(min(0.95, 0.55 + neg * 0.08), 3), "engine": "heuristic"}
    return {"label": "neutral", "confidence": 0.62, "engine": "heuristic"}


def heuristic_emotions(text: str) -> dict[str, float]:
    tokens = set(_stem_set(text))
    scores = dict.fromkeys(EMOTION_LABELS, 0.05)
    if tokens & JOY:
        scores["joy"] = 0.48
    if tokens & SURPRISE:
        scores["surprise"] = 0.25
    if tokens & FEAR:
        scores["fear"] = 0.28
    scores["neutral"] = max(0.1, 1.0 - sum(v for k, v in scores.items() if k != "neutral"))
    return {key: round(value, 3) for key, value in scores.items()}
