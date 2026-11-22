from typing import Any

from pymongo.errors import DuplicateKeyError

from app.db.mongo import IDEMPOTENCY_KEYS
from app.repositories.base import BaseRepository
from app.utils.time_utils import utc_now


class IdempotencyRepository(BaseRepository):
    collection_name = IDEMPOTENCY_KEYS

    def _identity(self, user_id: str | None, endpoint: str, key: str) -> dict:
        return {"user_id": user_id, "endpoint": endpoint, "key": key}

    def reserve(self, user_id: str | None, endpoint: str, key: str, request_hash: str) -> dict | None:
        """Atomically claim a key. Returns None if we own it, else the existing record."""
        doc = {
            **self._identity(user_id, endpoint, key),
            "request_hash": request_hash,
            "response": None,  # filled by complete(); None means "in flight"
            "created_at": utc_now(),  # BSON date: drives the TTL index
        }
        try:
            self.collection.insert_one(doc)
        except DuplicateKeyError:
            return self.collection.find_one(self._identity(user_id, endpoint, key))
        return None

    def complete(self, user_id: str | None, endpoint: str, key: str, response: Any) -> None:
        self.collection.update_one(self._identity(user_id, endpoint, key), {"$set": {"response": response}})

    def release(self, user_id: str | None, endpoint: str, key: str) -> None:
        self.collection.delete_one(self._identity(user_id, endpoint, key))
