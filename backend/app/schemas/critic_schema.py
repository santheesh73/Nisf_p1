from typing import Literal

from pydantic import BaseModel, Field


class CriticDirectiveSchema(BaseModel):
    target_dimension: str
    issue: str
    rewrite_instruction: str
    priority: int
    risk_level: str
    source: Literal["llm", "heuristic"] = Field(default="heuristic", description="Which engine wrote this directive.")
