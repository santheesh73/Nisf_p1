from contextlib import suppress
from datetime import datetime

from pymongo.errors import DuplicateKeyError

from app.db.mongo import REVOKED_TOKENS
from app.repositories.base import BaseRepository


class RevokedTokenRepository(BaseRepository):
    """Denylist of logged-out token ids (jti). Entries expire with the token via a TTL index."""

    collection_name = REVOKED_TOKENS

    def revoke(self, jti: str, expires_at: datetime) -> None:
        with suppress(DuplicateKeyError):  # concurrent logout of the same token
            self.collection.update_one({"_id": jti}, {"$setOnInsert": {"expires_at": expires_at}}, upsert=True)

    def is_revoked(self, jti: str) -> bool:
        return self.collection.find_one({"_id": jti}, {"_id": 1}) is not None
