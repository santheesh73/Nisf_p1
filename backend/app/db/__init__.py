"""MongoDB access (the only datastore). Services go through app.repositories."""

from app.db.mongo import (
    FEEDBACK_METRICS,
    MODEL_REGISTRY,
    OPTIMIZATION_JOBS,
    TEMPLATES,
    USERS,
    close_mongo,
    connect_mongo,
    get_collection,
    get_database,
    get_sync_collection,
    get_sync_database,
)

__all__ = [
    "FEEDBACK_METRICS",
    "MODEL_REGISTRY",
    "OPTIMIZATION_JOBS",
    "TEMPLATES",
    "USERS",
    "close_mongo",
    "connect_mongo",
    "get_collection",
    "get_database",
    "get_sync_collection",
    "get_sync_database",
]
