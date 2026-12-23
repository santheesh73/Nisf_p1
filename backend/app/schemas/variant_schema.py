from pydantic import BaseModel

from app.schemas.critic_schema import CriticDirectiveSchema
from app.schemas.fact_schema import FactCheckResult
from app.schemas.score_schema import ScoreBreakdown
from app.schemas.simulation_schema import SimulationResultSchema


class VariantOut(BaseModel):
    id: str | None = None
    iteration: int
    content: str
    source: str = "local"
    is_safe: bool = True
    angle: str | None = None  # persuasive strategy it was written from
    parent_id: str | None = None  # variant it was rewritten from ("original" for the user's copy)
    fact_check: FactCheckResult | None = None  # None = not checked (never in the running)
    score: ScoreBreakdown | None = None
    simulation: SimulationResultSchema | None = None
    critic_directives: list[CriticDirectiveSchema] = []
