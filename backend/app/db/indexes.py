"""MongoDB index definitions, applied at startup."""

import logging

from app.core.config import get_settings
from app.db.mongo import (
    FEEDBACK_METRICS,
    IDEMPOTENCY_KEYS,
    MODEL_REGISTRY,
    OPTIMIZATION_JOBS,
    TEMPLATES,
    USERS,
    get_database,
)

logger = logging.getLogger(__name__)


async def ensure_mongo_indexes() -> None:
    """Create/verify indexes. Failures are logged but never block application startup."""
    settings = get_settings()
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

        logger.info("mongodb_indexes_verified")
    except Exception as exc:
        logger.warning("mongodb_index_creation_failed", extra={"error": str(exc)})
