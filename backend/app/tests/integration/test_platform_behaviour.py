"""Rate limiting, error envelope, body limits, health probes, history/feedback/templates endpoints."""

import json

import pytest
from fastapi.testclient import TestClient

from app.core import rate_limit as rate_limit_module
from app.core.config import get_settings
from app.main import app

SCORE_BODY = {
    "text": "Build smarter campaigns with AI-powered insight.",
    "content_type": "ad",
    "tone": "clear",
    "platform": "web",
}


# ---- rate limiting ----------------------------------------------------------------------------


def test_rate_limit_headers_and_429(auth_client, rate_limits_on, monkeypatch):
    monkeypatch.setattr(rate_limit_module.RateLimiter, "limits", lambda self: {"score": (2, 3600)})
    first = auth_client.post("/api/v1/score", json=SCORE_BODY)
    assert first.status_code == 200
    assert first.headers["X-RateLimit-Limit"] == "2" and first.headers["X-RateLimit-Remaining"] == "1"
    assert auth_client.post("/api/v1/score", json=SCORE_BODY).status_code == 200
    blocked = auth_client.post("/api/v1/score", json=SCORE_BODY)
    assert blocked.status_code == 429
    assert blocked.json()["error"]["code"] == "rate_limit_exceeded"
    assert int(blocked.headers["Retry-After"]) >= 1
    assert blocked.headers["X-RateLimit-Remaining"] == "0"


def test_authenticated_requests_are_limited_per_user_not_per_ip(make_auth_client, rate_limits_on, monkeypatch):
    monkeypatch.setattr(rate_limit_module.RateLimiter, "limits", lambda self: {"score": (1, 3600)})
    alice, bob = make_auth_client("alice@example.com"), make_auth_client("bob@example.com")
    assert alice.post("/api/v1/score", json=SCORE_BODY).status_code == 200
    assert alice.post("/api/v1/score", json=SCORE_BODY).status_code == 429
    assert bob.post("/api/v1/score", json=SCORE_BODY).status_code == 200  # same IP, different user


def test_xff_is_ignored_unless_peer_is_a_trusted_proxy(anon_client, rate_limits_on, monkeypatch, settings_override):
    monkeypatch.setattr(rate_limit_module.RateLimiter, "limits", lambda self: {"login": (1, 3600)})
    body = {"email": "x@example.com", "password": "wrong-pass"}
    # Spoofed XFF values must not create fresh buckets when no proxy is trusted.
    codes = [
        anon_client.post("/api/v1/auth/login", json=body, headers={"X-Forwarded-For": f"9.9.9.{i}"}).status_code
        for i in range(3)
    ]
    assert codes == [401, 429, 429]


def test_xff_is_honoured_from_trusted_proxy():
    from starlette.requests import Request

    from app.core.net import client_ip

    def make(peer: str, xff: str) -> Request:
        scope = {
            "type": "http",
            "headers": [(b"x-forwarded-for", xff.encode())],
            "client": (peer, 1234),
            "method": "GET",
            "path": "/",
        }
        return Request(scope)

    settings = get_settings()
    settings.trusted_proxies = ["10.0.0.0/8"]
    assert client_ip(make("10.1.2.3", "203.0.113.9, 10.9.9.9")) == "203.0.113.9"
    assert client_ip(make("10.1.2.3", "198.51.100.1, 203.0.113.9")) == "203.0.113.9"  # rightmost untrusted
    assert client_ip(make("192.0.2.5", "203.0.113.9")) == "192.0.2.5"  # untrusted peer: header ignored
    assert client_ip(make("10.1.2.3", "")) == "10.1.2.3"
    settings.trusted_proxies = []
    assert client_ip(make("10.1.2.3", "203.0.113.9")) == "10.1.2.3"


def test_rate_limiter_falls_back_to_memory_when_redis_is_down(auth_client, rate_limits_on, monkeypatch):
    from app.core import redis_client

    redis_client.override_redis(None)
    monkeypatch.setattr(redis_client, "_down_until", 10**12)  # Redis stays "down"
    monkeypatch.setattr(rate_limit_module.RateLimiter, "limits", lambda self: {"score": (1, 3600)})
    assert auth_client.post("/api/v1/score", json=SCORE_BODY).status_code == 200
    assert auth_client.post("/api/v1/score", json=SCORE_BODY).status_code == 429


def test_redis_counter_uses_atomic_pipeline(auth_client, rate_limits_on, fake_redis, monkeypatch):
    monkeypatch.setattr(rate_limit_module.RateLimiter, "limits", lambda self: {"score": (5, 3600)})
    auth_client.post("/api/v1/score", json=SCORE_BODY)
    keys = fake_redis.keys("rate_limit:score:user:*")
    assert len(keys) == 1 and fake_redis.ttl(keys[0]) > 0  # INCR and EXPIRE landed together


# ---- error envelope / limits -----------------------------------------------------------------


def test_request_body_limit_applies_to_the_actual_stream(auth_client, settings_override):
    settings_override(max_request_bytes=300)
    big = json.dumps({**SCORE_BODY, "text": "a" * 1000})
    declared = auth_client.post("/api/v1/score", content=big, headers={"Content-Type": "application/json"})
    assert declared.status_code == 413 and declared.json()["error"]["code"] == "request_too_large"

    def chunks():  # chunked upload: no Content-Length header at all
        yield big[:400].encode()
        yield big[400:].encode()

    streamed = auth_client.post("/api/v1/score", content=chunks(), headers={"Content-Type": "application/json"})
    assert streamed.status_code == 413


def test_small_body_passes_limit(auth_client):
    assert auth_client.post("/api/v1/score", json=SCORE_BODY).status_code == 200


def test_validation_error_envelope_has_request_id_and_hides_input(auth_client):
    response = auth_client.post("/api/v1/score", json={"text": "", "audience": {"secret": "s3cret"}})
    assert response.status_code == 422
    error = response.json()["error"]
    assert error["code"] == "validation_error" and error["request_id"] == response.headers["x-request-id"]
    assert "s3cret" not in response.text


def test_incoming_request_id_is_echoed_and_garbage_is_replaced(auth_client):
    ok = auth_client.get("/api/v1/history", headers={"X-Request-ID": "trace-123"})
    assert ok.headers["x-request-id"] == "trace-123"
    bad = auth_client.get("/api/v1/history", headers={"X-Request-ID": "bad id\twith spaces" * 10})
    assert bad.headers["x-request-id"] != "bad id\twith spaces" * 10


def test_unhandled_errors_never_leak_stack_traces(auth_client, monkeypatch, settings_override):
    from app.services import history_service

    def boom(self, **kwargs):
        raise RuntimeError("db password is hunter2")

    monkeypatch.setattr(history_service.HistoryService, "list_jobs", boom)
    settings_override(debug=False)
    client = TestClient(app, raise_server_exceptions=False, headers=dict(auth_client.headers))
    response = client.get("/api/v1/history")
    assert response.status_code == 500
    assert response.json()["error"]["code"] == "internal_error"
    assert "hunter2" not in response.text and "Traceback" not in response.text
    assert "details" not in response.json()["error"]
    settings_override(debug=True)
    assert client.get("/api/v1/history").json()["error"]["details"] == {"exception": "RuntimeError"}


def test_database_errors_become_503(auth_client, monkeypatch):
    from pymongo.errors import ServerSelectionTimeoutError

    from app.services import history_service

    def down(self, **kwargs):
        raise ServerSelectionTimeoutError("mongodb://user:pass@host timed out")

    monkeypatch.setattr(history_service.HistoryService, "list_jobs", down)
    response = auth_client.get("/api/v1/history")
    assert response.status_code == 503 and "pass@host" not in response.text


def test_method_not_allowed_uses_envelope(auth_client):
    response = auth_client.delete("/api/v1/score")
    assert response.status_code == 405 and response.json()["error"]["code"] == "method_not_allowed"


def test_cors_allows_credentials_only_for_listed_origins(anon_client):
    allowed = anon_client.options(
        "/api/v1/auth/login",
        headers={"Origin": "http://localhost:5173", "Access-Control-Request-Method": "POST"},
    )
    assert allowed.headers["access-control-allow-origin"] == "http://localhost:5173"
    assert allowed.headers["access-control-allow-credentials"] == "true"
    denied = anon_client.options(
        "/api/v1/auth/login",
        headers={"Origin": "https://evil.example", "Access-Control-Request-Method": "POST"},
    )
    assert "access-control-allow-origin" not in denied.headers


# ---- health ---------------------------------------------------------------------------------


def test_health_live_and_alias(anon_client):
    assert anon_client.get("/health/live").json()["status"] == "ok"
    assert anon_client.get("/health").json()["status"] == "ok"
    assert anon_client.get("/api/v1/health").json()["status"] == "ok"


def test_health_ready_reports_each_dependency_separately(anon_client, mongo_db, monkeypatch):
    from app.api.v1 import health
    from app.db import mongo

    class FakeClient:
        class admin:
            @staticmethod
            def command(name):
                return {"ok": 1}

    monkeypatch.setattr(mongo, "get_sync_client", lambda: FakeClient())
    response = anon_client.get("/health/ready")
    assert response.status_code == 200
    body = response.json()
    assert set(body["checks"]) == {"mongo", "redis", "celery", "llm"}
    assert body["checks"]["mongo"]["status"] == "ok" and body["checks"]["redis"]["status"] == "ok"
    assert body["checks"]["celery"]["status"] == "down"  # no broker in tests; optional locally
    assert body["checks"]["llm"]["active"] == "local" and body["status"] == "degraded"
    assert health._check_llm()["judge_enabled"] is False


def test_health_ready_is_503_when_mongo_is_down(anon_client, monkeypatch):
    from app.db import mongo

    class Broken:
        class admin:
            @staticmethod
            def command(name):
                raise ConnectionError("refused")

    monkeypatch.setattr(mongo, "get_sync_client", lambda: Broken())
    response = anon_client.get("/health/ready")
    assert response.status_code == 503 and response.json()["checks"]["mongo"]["status"] == "down"


def test_health_ready_production_requires_redis_and_broker(anon_client, monkeypatch, settings_override):
    from app.db import mongo
    from app.services import job_dispatcher

    class Ok:
        class admin:
            @staticmethod
            def command(name):
                return {"ok": 1}

    monkeypatch.setattr(mongo, "get_sync_client", lambda: Ok())
    monkeypatch.setattr(job_dispatcher, "broker_available", lambda: False)
    settings_override(app_env="production", debug=False)
    assert anon_client.get("/health/ready").status_code == 503


# ---- history / feedback / templates -----------------------------------------------------------


def test_history_lists_only_my_jobs(auth_client, make_auth_client):
    auth_client.post("/api/v1/optimize", json={"text": "Launch our analytics platform.", "max_iterations": 1})
    other = make_auth_client("other@example.com")
    assert other.get("/api/v1/history").json()["count"] == 0
    mine = auth_client.get("/api/v1/history", params={"status": "completed", "limit": 5}).json()
    assert mine["count"] == 1 and mine["items"][0]["best_variant_preview"]


def test_feedback_roundtrip_and_ownership(auth_client, make_auth_client, mongo_db):
    job_id = auth_client.post(
        "/api/v1/optimize", json={"text": "Launch our analytics platform.", "max_iterations": 1}
    ).json()["job_id"]
    response = auth_client.post(
        "/api/v1/feedback", json={"job_id": job_id, "impressions": 200, "clicks": 20, "conversions": 4}
    )
    assert response.status_code == 200
    body = response.json()
    assert body["ctr"] == pytest.approx(0.1) and body["conversion_rate"] == pytest.approx(0.02)
    assert mongo_db["feedback_metrics"].count_documents({"job_id": job_id}) == 1
    other = make_auth_client("other@example.com")
    assert other.post("/api/v1/feedback", json={"job_id": job_id, "impressions": 1}).status_code == 404


def test_templates_are_seeded_into_mongo(auth_client, mongo_db):
    templates = auth_client.get("/api/v1/templates").json()
    assert {t["id"] for t in templates} == {"linkedin-ad", "email-subject"}
    assert mongo_db["templates"].count_documents({}) == 2
    assert len(auth_client.get("/api/v1/templates").json()) == 2  # idempotent


def test_score_endpoint_reports_engines(auth_client):
    body = auth_client.post("/api/v1/score", json=SCORE_BODY).json()
    assert body["engine"] == "heuristic"
    assert all(detail["engine"] == "heuristic" for detail in body["details"].values())
