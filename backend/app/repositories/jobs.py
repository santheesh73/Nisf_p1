from datetime import timedelta
from typing import Any

from app.core.config import get_settings
from app.core.exceptions import NotFoundError
from app.db.mongo import OPTIMIZATION_JOBS
from app.repositories.base import BaseRepository
from app.utils.time_utils import utc_now, utc_now_iso


class JobRepository(BaseRepository):
    collection_name = OPTIMIZATION_JOBS

    def insert(self, doc: dict) -> dict:
        doc.setdefault("expires_at", utc_now() + timedelta(days=get_settings().job_retention_days))
        self.collection.insert_one(doc)
        return doc

    def find(self, job_id: str, user_id: str | None = None) -> dict | None:
        query: dict[str, Any] = {"_id": job_id}
        if user_id is not None:
            query["user_id"] = user_id
        return self.collection.find_one(query)

    def get(self, job_id: str, user_id: str | None = None) -> dict:
        """Fetch a job; missing or foreign jobs raise the same NotFoundError."""
        doc = self.find(job_id, user_id)
        if doc is None:
            raise NotFoundError(f"Job {job_id} was not found")
        return doc

    def update(self, job_id: str, fields: dict, *, only_if_status_not: list[str] | None = None) -> bool:
        query: dict[str, Any] = {"_id": job_id}
        if only_if_status_not:
            query["status"] = {"$nin": only_if_status_not}
        update = {**fields, "updated_at": utc_now_iso()}
        result = self.collection.update_one(query, {"$set": update})
        return result.matched_count > 0

    def request_cancel(self, job_id: str) -> None:
        self.collection.update_one({"_id": job_id}, {"$set": {"cancel_requested": True}})

    def is_cancel_requested(self, job_id: str) -> bool:
        doc = self.collection.find_one({"_id": job_id}, {"cancel_requested": 1, "status": 1})
        return bool(doc and (doc.get("cancel_requested") or doc.get("status") == "cancelled"))

    def find_unfinished(self, terminal_statuses: list[str]) -> list[dict]:
        projection = {"status": 1, "heartbeat_at": 1, "created_at": 1, "updated_at": 1}
        return list(self.collection.find({"status": {"$nin": terminal_statuses}}, projection))

    def list_recent(self, query: dict, limit: int) -> list[dict]:
        return list(self.collection.find(query).sort("created_at", -1).limit(limit))
