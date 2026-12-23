import logging

from app.core.config import get_settings
from app.providers.llm.base_llm_provider import BaseLLMProvider
from app.providers.llm.groq_provider import GroqProvider
from app.providers.llm.http_providers import GeminiProvider, HuggingFaceProvider, OpenAIProvider
from app.providers.llm.local_provider import LocalLLMProvider

logger = logging.getLogger(__name__)


def get_llm_provider(name: str | None = None, model: str | None = None) -> BaseLLMProvider:
    """Build the writer provider, or another one when ``name``/``model`` override the configuration."""
    settings = get_settings()
    provider = (name or settings.llm_provider).strip().lower()
    if provider == "local":
        logger.info("llm_provider_selected", extra={"provider": "local", "reason": "LLM_PROVIDER is local"})
        return LocalLLMProvider()
    if provider == "groq":
        if settings.groq_api_key:
            try:
                selected = GroqProvider(api_key=settings.groq_api_key, model=model or settings.groq_model)
            except Exception as exc:
                if not settings.allow_llm_fallback:
                    raise RuntimeError("Groq initialization failed and local fallback is disabled.") from exc
                logger.warning(
                    "llm_provider_falling_back_to_local",
                    extra={
                        "requested_provider": "groq",
                        "reason": "Groq initialization failed",
                        "error": str(exc),
                    },
                )
                return LocalLLMProvider()
            logger.info("llm_provider_selected", extra={"provider": "groq", "model": selected.model})
            return selected
        if not settings.allow_llm_fallback:
            raise RuntimeError("GROQ_API_KEY is missing and local fallback is disabled.")
        logger.warning(
            "Groq API key missing. Falling back to local provider.",
            extra={"requested_provider": "groq", "reason": "GROQ_API_KEY is missing"},
        )
        return LocalLLMProvider()
    if provider == "openai" and settings.openai_api_key:
        return OpenAIProvider(settings.openai_api_key, model or settings.openai_model)
    if provider == "gemini" and settings.gemini_api_key:
        return GeminiProvider(settings.gemini_api_key, model or settings.gemini_model)
    if provider == "huggingface" and settings.huggingface_api_key:
        return HuggingFaceProvider(settings.huggingface_api_key, model or settings.huggingface_text_model)
    if provider not in {"local", "groq", "openai", "gemini", "huggingface"}:
        logger.warning("llm_provider_unknown_using_local", extra={"requested_provider": provider})
    elif not settings.allow_llm_fallback:
        raise RuntimeError(f"{provider.upper()}_API_KEY is missing and local fallback is disabled.")
    return LocalLLMProvider()


def get_judge_provider() -> BaseLLMProvider:
    """Provider that scores and compares copy: JUDGE_PROVIDER/JUDGE_MODEL, else the writer's."""
    settings = get_settings()
    if not (settings.judge_provider or settings.judge_model):
        return get_llm_provider()
    judge = get_llm_provider(settings.judge_provider, settings.judge_model)
    if judge.supports_json_completion:
        return judge
    logger.warning("judge_provider_unavailable_using_writer", extra={"requested_provider": settings.judge_provider})
    return get_llm_provider()
