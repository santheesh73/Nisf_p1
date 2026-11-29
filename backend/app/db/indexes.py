"""MongoDB index definitions, applied at startup."""

import logging
from typing import Any

from app.core.config import get_settings
from app.db.mongo import (
    FEEDBACK_METRICS,
    IDEMPOTENCY_KEYS,
    MODEL_REGISTRY,
    OPTIMIZATION_JOBS,
    REVOKED_TOKENS,
    TEMPLATES,
    USERS,
    get_database,
)

logger = logging.getLogger(__name__)


# Indexes the application's correctness depends on (not just speed): duplicate emails and duplicate
# idempotent jobs become possible without them.
CRITICAL_UNIQUE_INDEXES = {
    USERS: [("email", 1)],
    IDEMPOTENCY_KEYS: [("user_id", 1), ("endpoint", 1), ("key", 1)],
}


class IndexSetupError(RuntimeError):
    pass


async def ensure_mongo_indexes(strict: bool | None = None) -> None:
    """Create/verify indexes.

    ``strict`` (default: production) makes any failure fatal so the app refuses to start without the
    unique indexes it relies on; otherwise failures are logged and startup continues (local dev).
    """
    settings = get_settings()
    strict = settings.is_production if strict is None else strict
    try:
        db = get_database()
        jobs = db[OPTIMIZATION_JOBS]
        await jobs.create_index("status")
        await jobs.create_index([("user_id", 1), ("created_at", -1)])
        await jobs.create_index([("created_at", -1)])
        await jobs.create_index("input.content_type")
        await jobs.create_index("input.platform")
        # TTL: jobs are deleted `job_retention_days` after creation (expires_at is a BSON date).
        await jobs.create_index("expires_at", expireAfterSeconds=0)

        feedback = db[FEEDBACK_METRICS]
        await feedback.create_index("job_id")
        await feedback.create_index("variant_id")
        await feedback.create_index([("created_at", -1)])
        await feedback.create_index("user_id", sparse=True)

        await db[TEMPLATES].create_index("id", unique=True, sparse=True)
        await db[TEMPLATES].create_index("content_type")

        await db[MODEL_REGISTRY].create_index("provider", sparse=True)

        users = db[USERS]
        await users.create_index("email", unique=True)
        await users.create_index([("created_at", -1)])

        idempotency = db[IDEMPOTENCY_KEYS]
        await idempotency.create_index([("user_id", 1), ("endpoint", 1), ("key", 1)], unique=True)
        await idempotency.create_index("created_at", expireAfterSeconds=settings.idempotency_ttl_seconds)

        await db[REVOKED_TOKENS].create_index("expires_at", expireAfterSeconds=0)

        logger.info("mongodb_indexes_verified")
    except Exception as exc:
        if strict:
            logger.error("mongodb_index_creation_failed_refusing_to_start", extra={"error": str(exc)})
            raise IndexSetupError(
                "Could not create required MongoDB indexes (unique users.email and idempotency keys). "
                "Refusing to start: fix the database (e.g. remove duplicate emails) and restart."
            ) from exc
        logger.warning("mongodb_index_creation_failed", extra={"error": str(exc)})


def missing_critical_indexes(database: Any) -> list[str]:
    """Names of critical unique indexes that are absent (checked by /health/ready)."""
    missing = []
    for collection, keys in CRITICAL_UNIQUE_INDEXES.items():
        info = database[collection].index_information()
        if not any(spec.get("unique") and list(spec.get("key", [])) == keys for spec in info.values()):
            missing.append(f"{collection}({', '.join(name for name, _ in keys)})")
    return missing
