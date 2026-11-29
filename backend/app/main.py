import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1 import api_router
from app.api.v1.health import router as root_health_router
from app.core.config import find_unexpected_env_files, get_settings
from app.core.exceptions import register_exception_handlers
from app.core.logging import configure_logging
from app.core.middleware import BodySizeLimitMiddleware, RequestContextMiddleware
from app.db.indexes import ensure_mongo_indexes
from app.db.mongo import close_mongo, connect_mongo
from app.providers.llm import get_llm_provider

settings = get_settings()
configure_logging(settings.debug)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(application: FastAPI) -> AsyncIterator[None]:
    """Startup / shutdown lifecycle: provider selection log, MongoDB connection, indexes."""
    provider = get_llm_provider()
    logger.info(
        "startup_llm_provider_selected",
        extra={
            "app_env": settings.app_env,
            "provider": provider.name,
            "selected_llm_provider": settings.llm_provider,
            "configured_model": getattr(provider, "model", None),
            "judge_enabled": bool(settings.enable_llm_judge and provider.supports_json_completion),
        },
    )
    unexpected_env_files = [str(path) for path in find_unexpected_env_files()]
    if unexpected_env_files:
        logger.warning("unexpected_env_files_detected", extra={"paths": unexpected_env_files})
    await connect_mongo()
    await ensure_mongo_indexes()
    _sweep_stale_jobs()
    yield
    await close_mongo()


def _sweep_stale_jobs() -> None:
    """Fail jobs orphaned by a crash/restart so clients stop polling them. Never blocks startup."""
    from app.services.job_service import JobService

    try:
        failed = JobService().fail_stale_jobs()
        if failed:
            logger.warning("startup_stale_jobs_failed", extra={"count": failed})
    except Exception as exc:
        logger.warning("startup_stale_job_sweep_failed", extra={"error": str(exc)})


app = FastAPI(
    title=settings.app_name,
    debug=False,  # never let Starlette render tracebacks; our handlers own error output
    version="0.2.0",
    lifespan=lifespan,
)
# Middleware order: the last added is the outermost.
app.add_middleware(BodySizeLimitMiddleware)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.allowed_origins,  # explicit origins only (credentials are enabled)
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "Idempotency-Key", "X-CSRF-Token", "X-Request-ID"],
    expose_headers=[
        "X-Request-ID",
        "Retry-After",
        "X-RateLimit-Limit",
        "X-RateLimit-Remaining",
        "X-RateLimit-Reset",
        "Idempotent-Replayed",
    ],
)
app.add_middleware(RequestContextMiddleware)
register_exception_handlers(app)

app.include_router(root_health_router)
app.include_router(api_router, prefix="/api/v1")
