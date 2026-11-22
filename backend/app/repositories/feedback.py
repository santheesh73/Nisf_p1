from app.db.mongo import FEEDBACK_METRICS
from app.repositories.base import BaseRepository


class FeedbackRepository(BaseRepository):
    collection_name = FEEDBACK_METRICS

    def insert(self, doc: dict) -> None:
        self.collection.insert_one(doc)

    def list_for_job(self, job_id: str) -> list[dict]:
        return list(self.collection.find({"job_id": job_id}))
