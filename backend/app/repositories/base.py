from typing import Any

from app.db.mongo import get_sync_collection


class BaseRepository:
    collection_name: str

    @property
    def collection(self) -> Any:
        return get_sync_collection(self.collection_name)
