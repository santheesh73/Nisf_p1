from app.db.mongo import TEMPLATES
from app.repositories.base import BaseRepository


class TemplateRepository(BaseRepository):
    collection_name = TEMPLATES

    def list_all(self) -> list[dict]:
        return list(self.collection.find({}).sort("id", 1))

    def upsert(self, doc: dict) -> None:
        self.collection.update_one({"id": doc["id"]}, {"$set": doc}, upsert=True)
