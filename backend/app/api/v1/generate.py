from typing import Annotated

from fastapi import APIRouter, Depends, Header, Response

from app.core.auth import CurrentUser, get_current_user
from app.core.rate_limit import protect_endpoint
from app.schemas.generate_schema import GenerateTextRequest, GenerateTextResponse, GenerateVariant
from app.services.generation.generation_service import GenerationService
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
        variants = [
            GenerateVariant(
                id=f"v{index}",
                text=text,
                metadata={
                    "content_type": request.content_type,
                    "tone": request.tone,
                    "platform": request.platform,
                },
            )
            for index, text in enumerate(generated, start=1)
        ]
        return GenerateTextResponse(
            provider=service.provider_name,
            model=service.model_name,
            variant_count=len(variants),
            variants=variants,
        ).model_dump()

    if idempotency_key:
        user_id = None if current_user.is_dev else current_user.id
        body, replayed = IdempotencyService().run(
            user_id, "generate", idempotency_key, request.model_dump(), _generate
        )
        if replayed:
            response.headers["Idempotent-Replayed"] = "true"
    else:
        body = _generate()
    return GenerateTextResponse(**body)
