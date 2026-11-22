from app.services.safety.content_moderation import ContentModeration
from app.utils.text_utils import clamp


class SafetyScorer:
    """Heuristic safety score: 100 minus 35 per distinct moderation flag."""

    def __init__(self) -> None:
        self.moderation = ContentModeration()

    def score(self, text: str, **kwargs: object) -> float:
        flags = self.moderation.check(text)["flags"]
        return clamp(100 - len(flags) * 35)
