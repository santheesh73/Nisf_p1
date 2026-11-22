"""Shared fixtures: in-memory Mongo/Redis, settings overrides, and auth/anon API clients."""

import os

# Must run before `app` is imported: Settings reads the environment once.
os.environ.update(
    {
        "APP_ENV": "test",
        "DEBUG": "false",
        "JWT_SECRET_KEY": "test-secret-key-that-is-long-enough-for-hs256",
        "LLM_PROVIDER": "local",
        "ENABLE_TRANSFORMERS": "false",
        "JOB_EXECUTION_MODE": "inprocess",
        "RATE_LIMIT_ENABLED": "false",
        "AUTH_ENABLED": "true",
        "REDIS_URL": "redis://127.0.0.1:1/0",
        "CELERY_BROKER_URL": "redis://127.0.0.1:1/1",
        "CELERY_RESULT_BACKEND": "redis://127.0.0.1:1/2",
    }
)

import logging  # noqa: E402
from collections.abc import Callable, Iterator  # noqa: E402
from typing import Any  # noqa: E402

import fakeredis  # noqa: E402
import mongomock  # noqa: E402
import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.core import rate_limit as rate_limit_module  # noqa: E402
from app.core.cache import cache  # noqa: E402
from app.core.config import Settings, get_settings  # noqa: E402
from app.core.redis_client import override_redis, reset_redis  # noqa: E402
from app.db import mongo as mongo_module  # noqa: E402
from app.main import app  # noqa: E402
from app.providers.nlp import transformer_registry  # noqa: E402
from app.services import job_dispatcher  # noqa: E402

for noisy in ("pymongo", "pymongo.topology", "pymongo.serverSelection", "pymongo.connection"):
    logging.getLogger(noisy).setLevel(logging.WARNING)

DIRECTORY_MARKERS = {"unit", "integration", "e2e"}
MONGO_URL_ENV = "NISF_TEST_MONGO_URL"
TEST_PASSWORD = "StrongPassword123"


def pytest_collection_modifyitems(config, items):
    """Auto-mark by directory, and skip @mongo tests unless a real MongoDB is configured."""
    skip_mongo = pytest.mark.skip(reason=f"{MONGO_URL_ENV} not set (real MongoDB required)")
    for item in items:
        parts = set(item.path.parts)
        for marker in DIRECTORY_MARKERS & parts:
            item.add_marker(getattr(pytest.mark, marker))
        if "mongo" in item.keywords and not os.environ.get(MONGO_URL_ENV):
            item.add_marker(skip_mongo)


# --------------------------------------------------------------------------------------
# Settings
# --------------------------------------------------------------------------------------


@pytest.fixture(autouse=True)
def _isolated_settings() -> Iterator[None]:
    """Fresh Settings snapshot per test so overrides never leak."""
    get_settings.cache_clear()
    settings = get_settings()
    snapshot = settings.model_dump()
    yield
    for key, value in snapshot.items():
        setattr(settings, key, value)
    get_settings.cache_clear()


@pytest.fixture
def settings_override() -> Callable[..., Settings]:
    """Call with keyword args to mutate the live Settings for the current test."""

    def _apply(**overrides: Any) -> Settings:
        settings = get_settings()
        for key, value in overrides.items():
            setattr(settings, key, value)
        return settings

    return _apply


# --------------------------------------------------------------------------------------
# Datastores
# --------------------------------------------------------------------------------------


@pytest.fixture(autouse=True)
def mongo_db() -> Iterator[Any]:
    """In-memory MongoDB (mongomock) wired into the sync repository layer."""
    client = mongomock.MongoClient()
    db = client["nisf_test"]
    db["users"].create_index("email", unique=True)
    db["idempotency_keys"].create_index([("user_id", 1), ("endpoint", 1), ("key", 1)], unique=True)
    mongo_module.override_sync_database(db)
    yield db
    mongo_module.override_sync_database(None)


@pytest.fixture(autouse=True)
def fake_redis() -> Iterator[fakeredis.FakeRedis]:
    client = fakeredis.FakeRedis(decode_responses=True)
    override_redis(client)
    cache.clear_memory()
    rate_limit_module.reset_rate_limiter()
    job_dispatcher.reset_broker_cache()
    transformer_registry.reset_registry()
    yield client
    reset_redis()


@pytest.fixture
def rate_limits_on(settings_override) -> None:
    settings_override(rate_limit_enabled=True)


# --------------------------------------------------------------------------------------
# API clients
# --------------------------------------------------------------------------------------


@pytest.fixture
def anon_client() -> Iterator[TestClient]:
    """Client with no credentials: protected endpoints must answer 401."""
    yield TestClient(app)  # lifespan is skipped on purpose: Mongo is mongomock, see test_lifespan


def register_user(client: TestClient, email: str = "user@example.com", name: str = "Test User") -> dict:
    response = client.post(
        "/api/v1/auth/register", json={"email": email, "password": TEST_PASSWORD, "name": name}
    )
    assert response.status_code == 200, response.text
    return response.json()


@pytest.fixture
def auth_client() -> Iterator[TestClient]:
    """Client registered as a user and sending ``Authorization: Bearer``."""
    client = TestClient(app)
    body = register_user(client)
    client.cookies.clear()  # exercise the bearer path, not the cookie path
    client.headers["Authorization"] = f"Bearer {body['access_token']}"
    client.user = body["user"]  # type: ignore[attr-defined]
    yield client


@pytest.fixture
def make_auth_client() -> Callable[[str], TestClient]:
    """Factory for additional authenticated users (ownership/isolation tests)."""

    def _make(email: str) -> TestClient:
        client = TestClient(app)
        body = register_user(client, email=email, name=email.split("@")[0])
        client.cookies.clear()
        client.headers["Authorization"] = f"Bearer {body['access_token']}"
        client.user = body["user"]  # type: ignore[attr-defined]
        return client

    return _make
