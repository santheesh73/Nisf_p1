"""Repository tests: run on mongomock always, and on a real MongoDB when NISF_TEST_MONGO_URL is set."""

import os
import uuid

import pytest

from app.db import mongo as mongo_module
from app.repositories import (
    FeedbackRepository,
    IdempotencyRepository,
    JobRepository,
    TemplateRepository,
    UserRepository,
)
from app.repositories.users import DuplicateEmailError


def _real_database():
    import pymongo

    client = pymongo.MongoClient(os.environ["NISF_TEST_MONGO_URL"], serverSelectionTimeoutMS=3000)
    name = f"nisf_test_{uuid.uuid4().hex[:8]}"
    return client, client[name]


@pytest.fixture(params=["mongomock", pytest.param("real", marks=pytest.mark.mongo)])
def db(request, mongo_db):
    if request.param == "mongomock":
        yield mongo_db
        return
    client, database = _real_database()
    database["users"].create_index("email", unique=True)
    database["idempotency_keys"].create_index([("user_id", 1), ("endpoint", 1), ("key", 1)], unique=True)
    mongo_module.override_sync_database(database)
    yield database
    client.drop_database(database.name)
    client.close()


def test_users_unique_email_and_lookup(db):
    repo = UserRepository()
    user = repo.create(email="  A@Example.com ", password_hash="h", name=" Ann ")
    assert user["email"] == "a@example.com" and user["name"] == "Ann" and user["is_active"] is True
    assert repo.get_by_email("A@EXAMPLE.com")["_id"] == user["_id"]
    assert repo.get_by_id(user["_id"])["email"] == "a@example.com"
    with pytest.raises(DuplicateEmailError):
        repo.create(email="a@example.com", password_hash="h2", name="Other")
    repo.set_password_hash(user["_id"], "new-hash")
    assert repo.get_by_id(user["_id"])["password_hash"] == "new-hash"
    assert repo.get_by_email("nobody@example.com") is None


def test_jobs_crud_ownership_and_terminal_guard(db):
    repo = JobRepository()
    doc = repo.insert({"_id": "j1", "user_id": "u1", "status": "queued", "created_at": "2026-01-01"})
    assert doc["expires_at"] is not None  # TTL field is always set
    assert repo.find("j1", "u1") and repo.find("j1", "u2") is None
    assert repo.get("j1")["user_id"] == "u1"
    from app.core.exceptions import NotFoundError

    with pytest.raises(NotFoundError):
        repo.get("missing")
    with pytest.raises(NotFoundError):
        repo.get("j1", "intruder")
    assert repo.update("j1", {"status": "running"}) is True
    assert repo.update("j1", {"status": "completed"}) is True
    assert repo.update("j1", {"status": "scoring"}, only_if_status_not=["completed", "failed"]) is False
    assert repo.find("j1")["status"] == "completed" and repo.find("j1")["updated_at"]
    assert repo.update("nope", {"status": "x"}) is False


def test_job_cancel_flag_and_history_listing(db):
    repo = JobRepository()
    for index in range(3):
        repo.insert({"_id": f"j{index}", "user_id": "u1", "status": "queued", "created_at": f"2026-01-0{index + 1}"})
    assert repo.is_cancel_requested("j0") is False
    repo.request_cancel("j0")
    assert repo.is_cancel_requested("j0") is True
    repo.update("j1", {"status": "cancelled"})
    assert repo.is_cancel_requested("j1") is True
    assert repo.is_cancel_requested("unknown") is False
    listed = repo.list_recent({"user_id": "u1"}, limit=2)
    assert [job["_id"] for job in listed] == ["j2", "j1"]


def test_feedback_repository(db):
    repo = FeedbackRepository()
    repo.insert({"_id": "f1", "job_id": "j1", "clicks": 3})
    repo.insert({"_id": "f2", "job_id": "other"})
    assert [doc["_id"] for doc in repo.list_for_job("j1")] == ["f1"]


def test_templates_upsert_is_idempotent(db):
    repo = TemplateRepository()
    repo.upsert({"id": "t1", "name": "One"})
    repo.upsert({"id": "t1", "name": "Renamed"})
    repo.upsert({"id": "t0", "name": "Zero"})
    assert [t["id"] for t in repo.list_all()] == ["t0", "t1"] and repo.list_all()[1]["name"] == "Renamed"


def test_idempotency_reserve_complete_release(db):
    repo = IdempotencyRepository()
    assert repo.reserve("u1", "optimize", "k", "hash") is None  # we own it
    existing = repo.reserve("u1", "optimize", "k", "hash")
    assert existing["response"] is None and existing["request_hash"] == "hash"  # in flight
    repo.complete("u1", "optimize", "k", {"job_id": "j1"})
    assert repo.reserve("u1", "optimize", "k", "hash")["response"] == {"job_id": "j1"}
    assert repo.reserve("u2", "optimize", "k", "hash") is None  # scoped per user
    repo.release("u1", "optimize", "k")
    assert repo.reserve("u1", "optimize", "k", "hash") is None


# ---- indexes -------------------------------------------------------------------------------------


async def test_ensure_indexes_creates_unique_email_ttl_and_idempotency_indexes():
    from mongomock_motor import AsyncMongoMockClient

    from app.db.indexes import ensure_mongo_indexes

    database = AsyncMongoMockClient()["idx_test"]
    mongo_module.override_async_database(database)
    try:
        await ensure_mongo_indexes()
        users = await database["users"].index_information()
        assert any(info.get("unique") and info["key"] == [("email", 1)] for info in users.values())
        jobs = await database["optimization_jobs"].index_information()
        assert any(info["key"] == [("expires_at", 1)] and info.get("expireAfterSeconds") == 0 for info in jobs.values())
        assert any(info["key"] == [("user_id", 1), ("created_at", -1)] for info in jobs.values())
        keys = await database["idempotency_keys"].index_information()
        assert any(info.get("unique") for info in keys.values())
    finally:
        mongo_module.override_async_database(None)


async def test_ensure_indexes_never_raises(monkeypatch):
    from app.db import indexes

    def boom():
        raise RuntimeError("no database")

    monkeypatch.setattr(indexes, "get_database", boom)
    await indexes.ensure_mongo_indexes()  # logged, not raised


@pytest.mark.mongo
async def test_ensure_indexes_against_real_mongodb():
    from motor.motor_asyncio import AsyncIOMotorClient

    from app.db.indexes import ensure_mongo_indexes

    client = AsyncIOMotorClient(os.environ["NISF_TEST_MONGO_URL"], serverSelectionTimeoutMS=3000)
    database = client[f"nisf_idx_{uuid.uuid4().hex[:8]}"]
    mongo_module.override_async_database(database)
    try:
        await ensure_mongo_indexes()
        info = await database["optimization_jobs"].index_information()
        assert any(i.get("expireAfterSeconds") == 0 for i in info.values())
        assert any(i.get("unique") for i in (await database["users"].index_information()).values())
    finally:
        mongo_module.override_async_database(None)
        await client.drop_database(database.name)
        client.close()


# ---- connection helpers + lifespan -----------------------------------------------------------------


async def test_connect_and_close_mongo(monkeypatch):
    from mongomock_motor import AsyncMongoMockClient

    monkeypatch.setattr(mongo_module, "AsyncIOMotorClient", lambda *a, **k: AsyncMongoMockClient())
    await mongo_module.connect_mongo()
    assert mongo_module.get_database() is not None
    assert mongo_module.get_collection("users") is not None
    await mongo_module.close_mongo()
    with pytest.raises(RuntimeError):
        mongo_module.get_database()


async def test_connect_mongo_raises_clear_error_when_unreachable(monkeypatch):
    class Dead:
        class admin:
            @staticmethod
            async def command(name):
                raise ConnectionError("refused")

        def __getitem__(self, name):
            return self

        def close(self):
            pass

    monkeypatch.setattr(mongo_module, "AsyncIOMotorClient", lambda *a, **k: Dead())
    with pytest.raises(RuntimeError, match="MongoDB connection failed"):
        await mongo_module.connect_mongo()


def test_lifespan_connects_indexes_and_closes(monkeypatch):
    from fastapi.testclient import TestClient
    from mongomock_motor import AsyncMongoMockClient

    from app import main

    monkeypatch.setattr(mongo_module, "AsyncIOMotorClient", lambda *a, **k: AsyncMongoMockClient())
    with TestClient(main.app) as client:
        assert client.get("/health/live").status_code == 200
        assert mongo_module.get_database() is not None
    with pytest.raises(RuntimeError):
        mongo_module.get_database()


def test_sync_client_helpers_are_lazy(monkeypatch):
    import mongomock

    monkeypatch.setattr(mongo_module, "MongoClient", lambda *a, **k: mongomock.MongoClient())
    mongo_module.override_sync_database(None)
    mongo_module._sync_client = None
    assert mongo_module.get_sync_collection("users") is not None
    assert mongo_module.get_sync_client() is mongo_module.get_sync_client()
    mongo_module._sync_client = None
    mongo_module.override_sync_database(None)
