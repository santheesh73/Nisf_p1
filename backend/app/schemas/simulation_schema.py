from typing import Literal

from pydantic import BaseModel

SimulationEngine = Literal["transformer", "heuristic", "llm"]


class SentimentResult(BaseModel):
    label: str
    confidence: float
    engine: SimulationEngine = "heuristic"


class SimulationResultSchema(BaseModel):
    sentiment: SentimentResult
    emotions: dict[str, float]
    emotion_engine: SimulationEngine = "heuristic"
