import uuid

from pymongo.errors import DuplicateKeyError

from app.core.exceptions import NISFError
from app.db.mongo import USERS
from app.repositories.base import BaseRepository
from app.utils.time_utils import utc_now_iso


class DuplicateEmailError(NISFError):
    status_code = 409
    code = "duplicate_email"


class UserRepository(BaseRepository):
    collection_name = USERS

    def create(self, *, email: str, password_hash: str, name: str) -> dict:
        now = utc_now_iso()
        doc = {
            "_id": str(uuid.uuid4()),
            "email": email.strip().lower(),
            "password_hash": password_hash,
            "name": name.strip(),
            "created_at": now,
            "updated_at": now,
            "is_active": True,
        }
        try:
            self.collection.insert_one(doc)
        except DuplicateKeyError as exc:
            raise DuplicateEmailError("A user with this email already exists.") from exc
        return doc

    def get_by_email(self, email: str) -> dict | None:
        return self.collection.find_one({"email": email.strip().lower()})

    def get_by_id(self, user_id: str) -> dict | None:
        return self.collection.find_one({"_id": user_id})

    def set_password_hash(self, user_id: str, password_hash: str) -> None:
        self.collection.update_one(
            {"_id": user_id}, {"$set": {"password_hash": password_hash, "updated_at": utc_now_iso()}}
        )
