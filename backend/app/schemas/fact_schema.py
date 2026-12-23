from typing import Literal

from pydantic import BaseModel, Field


class FactIssue(BaseModel):
    quote: str  # words from the copy that make the claim
    problem: str


class FactCheckResult(BaseModel):
    """``corrected`` = an earlier wording failed and was fixed; ``issues`` then lists what was wrong."""

    status: Literal["passed", "corrected", "rejected"]
    engine: Literal["llm", "rules"]  # "rules" = only numbers were checked
    issues: list[FactIssue] = Field(default_factory=list)
