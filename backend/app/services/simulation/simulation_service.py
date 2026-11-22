from app.schemas.simulation_schema import SimulationResultSchema
from app.services.simulation.emotion_service import EmotionService
from app.services.simulation.sentiment_service import SentimentService


class SimulationService:
    """Audience simulation: sentiment + emotion, each reporting the engine that produced it."""

    def __init__(self) -> None:
        self.sentiment = SentimentService()
        self.emotion = EmotionService()

    def simulate(self, text: str) -> SimulationResultSchema:
        emotions, emotion_engine = self.emotion.analyze_with_engine(text)
        return SimulationResultSchema(
            sentiment=self.sentiment.analyze(text),
            emotions=emotions,
            emotion_engine=emotion_engine,  # type: ignore[arg-type]
        )
