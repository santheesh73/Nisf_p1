"""Liveness and readiness probes. ``/health/ready`` reports each dependency separately."""

import logging
from typing import Any

from fastapi import APIRouter, Response, status
from redis.exceptions import RedisError

from app.core.config import get_settings
from app.core.redis_client import get_redis

router = APIRouter(tags=["health"])
logger = logging.getLogger(__name__)


def _check_mongo() -> dict[str, Any]:
    from app.db.mongo import get_sync_client

    try:
        get_sync_client().admin.command("ping")
        return {"status": "ok"}
    except Exception as exc:
        return {"status": "down", "error": type(exc).__name__}


def _check_redis() -> dict[str, Any]:
    client = get_redis()
    if client is None:
        return {"status": "down"}
    try:
        client.ping()
        return {"status": "ok"}
    except (RedisError, OSError) as exc:
        return {"status": "down", "error": type(exc).__name__}


def _check_celery() -> dict[str, Any]:
    from app.services.job_dispatcher import broker_available

    if not broker_available():
        return {"status": "down", "detail": "broker unreachable"}
    from app.workers.celery_app import celery_app

    try:
        workers = celery_app.control.inspect(timeout=0.5).ping() or {}
    except Exception:
        workers = {}
    return {"status": "ok" if workers else "degraded", "workers": len(workers)}


def _check_llm() -> dict[str, Any]:
    from app.providers.llm import get_llm_provider

    settings = get_settings()
    try:
        provider = get_llm_provider()
    except RuntimeError as exc:
        return {"status": "down", "requested": settings.llm_provider, "error": str(exc)}
    degraded = provider.name != settings.llm_provider
    return {
        "status": "degraded" if degraded else "ok",
        "requested": settings.llm_provider,
        "active": provider.name,
        "model": provider.model,
        "judge_enabled": bool(settings.enable_llm_judge and provider.supports_json_completion),
    }


@router.get("/health/live")
def live() -> dict:
    """Process is up (no dependency checks)."""
    return {"status": "ok", "service": "nisf-backend"}


@router.get("/health/ready")
def ready(response: Response) -> dict:
    settings = get_settings()
    checks = {
        "mongo": _check_mongo(),
        "redis": _check_redis(),
        "celery": _check_celery(),
        "llm": _check_llm(),
    }
    required = ["mongo"] + (["redis", "celery"] if settings.is_production else [])
    ok = all(
        checks[name]["status"] == "ok" or (name == "celery" and checks[name]["status"] == "degraded")
        for name in required
    )
    if not ok:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    overall = "ok" if all(c["status"] == "ok" for c in checks.values()) else ("degraded" if ok else "down")
    return {"status": overall, "service": "nisf-backend", "checks": checks}


@router.get("/health")
def health() -> dict:
    """Backwards-compatible liveness alias."""
    return {"status": "ok", "service": "nisf-backend"}
