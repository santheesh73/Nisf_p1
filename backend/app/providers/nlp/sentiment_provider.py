from app.providers.nlp.heuristics import heuristic_sentiment
from app.providers.nlp.transformer_registry import get_pipeline

MAX_CHARS = 512


class SentimentProvider:
    """Transformer sentiment when available; otherwise the labelled heuristic. Reports its engine."""

    def __init__(self, model_name: str | None = None) -> None:
        self.model_name = model_name

    def analyze(self, text: str) -> dict:
        pipe = get_pipeline("sentiment-analysis", self.model_name or "")
        if pipe is not None:
            try:
                raw = pipe(text[:MAX_CHARS])[0]
                label = str(raw["label"]).lower()
                if label in {"pos", "positive", "label_2"}:
                    label = "positive"
                elif label in {"neg", "negative", "label_0"}:
                    label = "negative"
                else:
                    label = "neutral"
                return {"label": label, "confidence": round(float(raw["score"]), 3), "engine": "transformer"}
            except Exception:
                pass  # fall through to the heuristic rather than failing the request
        return heuristic_sentiment(text)
