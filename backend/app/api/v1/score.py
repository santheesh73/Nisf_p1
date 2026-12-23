from fastapi import APIRouter, Depends

from app.core.auth import CurrentUser, get_current_user
from app.core.rate_limit import protect_endpoint
from app.providers.llm import get_judge_provider
from app.schemas.score_schema import SafetyStatus, ScoreRequest, ScoreResponse
from app.services.safety import SafetyService
from app.services.scoring import ScoringService
from app.services.simulation import SimulationService

router = APIRouter(prefix="/score", tags=["score"])


@router.post("", response_model=ScoreResponse, dependencies=[Depends(protect_endpoint("score"))])
def score_text(
    payload: ScoreRequest,
    _current_user: CurrentUser = Depends(get_current_user),
) -> ScoreResponse:
    simulation = SimulationService().simulate(payload.text)
    score = ScoringService().score_text(
        payload.text,
        content_type=payload.content_type,
        tone=payload.tone,
        platform=payload.platform,
        emotions=simulation.emotions,
        brand_terms=payload.brand_terms,
    )
    checked = SafetyService(provider=get_judge_provider()).check_output(payload.text)
    return ScoreResponse(
        **score.model_dump(),
        simulation=simulation,
        safety_check=SafetyStatus(
            safe=checked["safe"],
            flags=[*checked["flags"], *(["prompt_injection"] if checked["prompt_injection"] else [])],
        ),
    )
