from app.providers.nlp.heuristics import EMOTION_LABELS, heuristic_emotions
from app.providers.nlp.transformer_registry import get_pipeline

MAX_CHARS = 512


class EmotionProvider:
    labels = EMOTION_LABELS

    def __init__(self, model_name: str | None = None) -> None:
        self.model_name = model_name

    def analyze_with_engine(self, text: str) -> tuple[dict[str, float], str]:
        pipe = get_pipeline("text-classification", self.model_name or "", top_k=None)
        if pipe is not None:
            try:
                raw = pipe(text[:MAX_CHARS])[0]
                scores = {item["label"].lower(): round(float(item["score"]), 3) for item in raw}
                return {label: scores.get(label, 0.0) for label in self.labels}, "transformer"
            except Exception:
                pass
        return heuristic_emotions(text), "heuristic"

    def analyze(self, text: str) -> dict[str, float]:
        return self.analyze_with_engine(text)[0]
