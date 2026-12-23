from typing import Annotated

from fastapi import APIRouter, Depends, Header, Response

from app.core.auth import CurrentUser, get_current_user
from app.core.config import get_settings
from app.core.notices import OFFLINE_PROVIDER_NOTICE
from app.core.parallel import parallel_map
from app.core.rate_limit import protect_endpoint
from app.providers.llm import get_judge_provider, get_llm_provider
from app.schemas.generate_schema import GenerateTextRequest, GenerateTextResponse, GenerateVariant
from app.services.facts import FactChecker, FactSource
from app.services.generation.generation_service import GenerationService, ensure_language_supported
from app.services.idempotency_service import IdempotencyService

router = APIRouter(prefix="/generate", tags=["generate"])


@router.post(
    "/text",
    response_model=GenerateTextResponse,
    dependencies=[Depends(protect_endpoint("generate"))],
)
def generate_text(
    request: GenerateTextRequest,
    response: Response,
    current_user: Annotated[CurrentUser, Depends(get_current_user)],
    idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key")] = None,
) -> GenerateTextResponse:
    ensure_language_supported(get_llm_provider().name, request.text, request.brief)  # fail fast, before any job exists

    def _generate() -> dict:
        service = GenerationService()
        generated = service.generate_variants(
            text=request.text,
            brief=request.brief,
            content_type=request.content_type,
            tone=request.tone,
            platform=request.platform,
            count=request.variant_count,
            brand_terms=request.brand_terms,
        )
        source = FactSource(request.text, request.brief, tuple(request.brand_terms))
        checker = FactChecker(get_judge_provider(), service.provider) if get_settings().enable_fact_check else None
        checks = parallel_map(lambda copy: checker.result(copy, source) if checker else None, generated)
        variants = [
            GenerateVariant(
                id=f"v{index}",
                text=text,
                metadata={
                    "content_type": request.content_type,
                    "tone": request.tone,
                    "platform": request.platform,
                },
                fact_check=check,
            )
            for index, (text, check) in enumerate(zip(generated, checks, strict=True), start=1)
        ]
        return GenerateTextResponse(
            provider=service.provider_name,
            model=service.model_name,
            variant_count=len(variants),
            variants=variants,
            notices=[OFFLINE_PROVIDER_NOTICE] if service.provider_name == "local" else [],
        ).model_dump()

    if idempotency_key:
        user_id = None if current_user.is_dev else current_user.id
        body, replayed = IdempotencyService().run(user_id, "generate", idempotency_key, request.model_dump(), _generate)
        if replayed:
            response.headers["Idempotent-Replayed"] = "true"
    else:
        body = _generate()
    return GenerateTextResponse(**body)
