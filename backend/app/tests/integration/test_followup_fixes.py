"""Regression tests for the follow-up fixes to the scenario review's weaknesses."""

from datetime import timedelta

import httpx
import pytest

from app.core.constants import JobStatus
from app.schemas.optimize_schema import OptimizeRequest
from app.services.job_service import STALE_QUEUED_MESSAGE, STALE_RUNNING_MESSAGE, JobService
from app.utils.time_utils import utc_now

PAYLOAD = {"text": "Launch our AI analytics platform for small teams.", "max_iterations": 1}


# ---- 1. Unicode / non-English -----------------------------------------------------------------


def test_tokenisers_keep_accented_letters():
    from app.providers.llm.local_provider import LocalLLMProvider
    from app.utils.stemmer import stems
    from app.utils.text_utils import words

    assert words("Café crème, déjà vu!") == ["café", "crème", "déjà", "vu"]
    assert stems("cafés") == ["café"]
    variants = LocalLLMProvider().generate_variants(
        "Order the Café Noir espresso blend for slow Sunday mornings", "ad", "clear", "web", 3
    )
    assert variants and not any(" Caf " in f" {v} " or "Caf N" in v for v in variants)


@pytest.mark.parametrize(
    ("text", "english"),
    [
        ("Launch our analytics platform for small teams today.", True),
        ("Try our café latte for busy mornings.", True),
        ("مرحبا بكم في متجرنا الجديد اليوم", False),
        ("日本語のコピーをテストします。今すぐ購入。", False),
        ("Lancez votre café avec nous maintenant pour le plaisir", False),
        ("Descubre los mejores precios para tu casa con nosotros", False),
        ("🚀🚀🚀", True),
    ],
)
def test_language_detection(text, english):
    from app.utils.language import is_probably_english

    assert is_probably_english(text) is english


@pytest.mark.parametrize(
    "text", ["مرحبا بكم في متجرنا الجديد اليوم", "Lancez votre café avec nous maintenant pour le plaisir"]
)
def test_offline_provider_rejects_non_english_with_a_clear_422_and_no_job(auth_client, mongo_db, text):
    response = auth_client.post("/api/v1/optimize", json={"text": text})
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "unsupported_language"
    assert "LLM provider" in response.json()["error"]["message"]
    assert mongo_db["optimization_jobs"].count_documents({}) == 0
    assert auth_client.post("/api/v1/generate/text", json={"text": text}).status_code == 422


def test_non_english_is_allowed_when_an_llm_provider_is_configured(auth_client, monkeypatch):
    from app.api.v1 import optimize
    from app.tests.helpers import ScriptedProvider

    monkeypatch.setattr(optimize, "get_llm_provider", lambda: ScriptedProvider())
    from app.services.job_dispatcher import choose_executor  # noqa: F401  (in-process run uses local generator)

    monkeypatch.setattr("app.services.generation.generation_service.ensure_language_supported", lambda *a: None)
    response = auth_client.post(
        "/api/v1/optimize", json={"text": "مرحبا بكم في متجرنا الجديد اليوم", "max_iterations": 1}
    )
    assert response.status_code == 202


def test_scoring_non_english_copy_carries_a_warning(auth_client):
    body = auth_client.post("/api/v1/score", json={"text": "مرحبا بكم في متجرنا الجديد اليوم"}).json()
    assert body["warnings"] and "English" in body["warnings"][0]
    english = auth_client.post("/api/v1/score", json={"text": "Save time on invoices today."}).json()
    assert english["warnings"] == []


# ---- 2. Placeholder consistency --------------------------------------------------------------------


@pytest.mark.parametrize("field", ["text", "brief"])
def test_optimize_rejects_placeholders_like_generate(auth_client, field):
    response = auth_client.post("/api/v1/optimize", json={field: "string"})
    assert response.status_code == 422
    assert "placeholder" in str(response.json()["error"]["details"])


def test_optimize_normalises_whitespace(auth_client, mongo_db):
    job_id = auth_client.post("/api/v1/optimize", json={"text": "  Launch   our\ttool  ", "max_iterations": 1}).json()[
        "job_id"
    ]
    assert mongo_db["optimization_jobs"].find_one({"_id": job_id})["input"]["text"] == "Launch our tool"


# ---- 3. Indexes ----------------------------------------------------------------------------------


async def test_index_failure_is_fatal_when_strict(monkeypatch):
    from app.db import indexes

    def boom():
        raise RuntimeError("duplicate key error building users.email")

    monkeypatch.setattr(indexes, "get_database", boom)
    with pytest.raises(indexes.IndexSetupError, match="Refusing to start"):
        await indexes.ensure_mongo_indexes(strict=True)
    await indexes.ensure_mongo_indexes(strict=False)  # local: logged only


async def test_index_strictness_defaults_to_production(monkeypatch, settings_override):
    from app.db import indexes

    monkeypatch.setattr(indexes, "get_database", lambda: (_ for _ in ()).throw(RuntimeError("x")))
    await indexes.ensure_mongo_indexes()  # test env: not strict
    settings_override(app_env="production", debug=False)
    with pytest.raises(indexes.IndexSetupError):
        await indexes.ensure_mongo_indexes()


def test_readiness_flags_missing_unique_indexes(anon_client, mongo_db, settings_override):
    from app.db.indexes import missing_critical_indexes

    mongo_db["users"].drop_indexes()
    assert missing_critical_indexes(mongo_db) == ["users(email)"]
    local = anon_client.get("/health/ready")
    assert local.status_code == 200
    assert local.json()["checks"]["mongo"] == {"status": "degraded", "missing_unique_indexes": ["users(email)"]}
    settings_override(app_env="production", debug=False)
    assert anon_client.get("/health/ready").status_code == 503


# ---- 4. Stale jobs -------------------------------------------------------------------------------


def _job(auth_client, **fields):
    jobs = JobService()
    job_id = jobs.create_job(OptimizeRequest(**PAYLOAD), user_id=auth_client.user["id"])["_id"]
    if fields:
        jobs.repo.collection.update_one({"_id": job_id}, {"$set": fields})
    return job_id


def test_running_job_without_heartbeat_is_failed_on_read(auth_client, settings_override):
    settings_override(job_timeout_seconds=300, stale_job_grace_seconds=120)
    job_id = _job(auth_client, status="scoring", heartbeat_at=utc_now() - timedelta(seconds=600))
    status = auth_client.get(f"/api/v1/jobs/{job_id}/status").json()
    assert status["status"] == "failed" and status["error"] == STALE_RUNNING_MESSAGE
    assert auth_client.get(f"/api/v1/jobs/{job_id}/result").json()["status"] == "failed"


def test_live_running_job_is_left_alone(auth_client):
    job_id = _job(auth_client, status="scoring", heartbeat_at=utc_now())
    assert auth_client.get(f"/api/v1/jobs/{job_id}/status").json()["status"] == "scoring"


def test_old_queued_job_is_failed_but_fresh_one_waits(auth_client, settings_override):
    settings_override(queued_job_timeout_seconds=60)
    old = _job(auth_client, created_at=(utc_now() - timedelta(minutes=5)).isoformat())
    fresh = _job(auth_client)
    assert auth_client.get(f"/api/v1/jobs/{old}/status").json()["error"] == STALE_QUEUED_MESSAGE
    assert auth_client.get(f"/api/v1/jobs/{fresh}/status").json()["status"] == "queued"


def test_legacy_job_falls_back_to_updated_at(auth_client):
    job_id = _job(auth_client, status="running", heartbeat_at=None, updated_at="2020-01-01T00:00:00+00:00")
    assert auth_client.get(f"/api/v1/jobs/{job_id}/status").json()["status"] == "failed"


def test_startup_sweep_fails_orphans_only(auth_client):
    from app.main import _sweep_stale_jobs

    dead = _job(auth_client, status="generating", heartbeat_at=utc_now() - timedelta(hours=2))
    alive = _job(auth_client, status="generating", heartbeat_at=utc_now())
    done = _job(auth_client, status="completed", heartbeat_at=utc_now() - timedelta(days=3))
    assert JobService().fail_stale_jobs() == 1
    _sweep_stale_jobs()  # idempotent, never raises
    jobs = JobService()
    assert jobs.get_job(dead)["status"] == "failed"
    assert jobs.get_job(alive)["status"] == "generating"
    assert jobs.get_job(done)["status"] == "completed"


def test_progress_and_status_writes_refresh_the_heartbeat(auth_client):
    jobs = JobService()
    job_id = _job(auth_client)
    jobs.update_job_status(job_id, JobStatus.RUNNING)
    first = jobs.get_job(job_id)["heartbeat_at"]
    jobs.update_progress(job_id, iteration=1, total_iterations=1, percent=50, stage="scoring")
    assert first is not None and jobs.get_job(job_id)["heartbeat_at"] >= first


def test_completed_job_is_never_stale(auth_client):
    job_id = auth_client.post("/api/v1/optimize", json=PAYLOAD).json()["job_id"]
    JobService().repo.collection.update_one({"_id": job_id}, {"$set": {"heartbeat_at": utc_now() - timedelta(days=9)}})
    assert auth_client.get(f"/api/v1/jobs/{job_id}/status").json()["status"] == "completed"


def test_late_worker_cannot_resurrect_a_job_failed_as_stale(auth_client):
    job_id = _job(auth_client, status="scoring", heartbeat_at=utc_now() - timedelta(hours=1))
    auth_client.get(f"/api/v1/jobs/{job_id}/status")
    JobService().update_job_status(job_id, JobStatus.CRITICIZING)
    assert JobService().get_job(job_id)["status"] == "failed"


# ---- 5. Token revocation -------------------------------------------------------------------------


def test_logout_revokes_the_bearer_token_server_side(auth_client):
    assert auth_client.get("/api/v1/auth/me").status_code == 200
    assert auth_client.post("/api/v1/auth/logout").status_code == 204
    response = auth_client.get("/api/v1/auth/me")
    assert response.status_code == 401 and "signed out" in response.json()["error"]["message"]


def test_cookie_logout_revokes_that_session_but_not_other_sessions(anon_client):
    from fastapi.testclient import TestClient

    from app.main import app

    creds = {"email": "c@example.com", "password": "StrongPassword123"}
    anon_client.post("/api/v1/auth/register", json={**creds, "name": "C"})
    cookie_token = anon_client.cookies.get("nisf_access")
    other_session = TestClient(app).post("/api/v1/auth/login", json=creds).json()["access_token"]
    anon_client.post("/api/v1/auth/logout")  # cookie-authenticated logout

    attacker = TestClient(app)
    assert attacker.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {cookie_token}"}).status_code == 401
    assert attacker.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {other_session}"}).status_code == 200


def test_logout_without_or_with_garbage_token_is_harmless(anon_client):
    assert anon_client.post("/api/v1/auth/logout").status_code == 204
    assert anon_client.post("/api/v1/auth/logout", headers={"Authorization": "Bearer garbage"}).status_code == 204


def test_tokens_without_jti_are_rejected():
    import jwt
    from fastapi import HTTPException

    from app.core.auth import decode_access_token
    from app.core.config import get_settings

    token = jwt.encode(
        {"sub": "u", "exp": utc_now() + timedelta(minutes=5)}, get_settings().jwt_secret_key, algorithm="HS256"
    )
    with pytest.raises(HTTPException):
        decode_access_token(token)


def test_revocation_entries_expire_with_the_token(auth_client, mongo_db):
    auth_client.post("/api/v1/auth/logout")
    entry = mongo_db["revoked_tokens"].find_one({})
    assert entry is not None and entry["expires_at"] is not None
    auth_client.post("/api/v1/auth/logout")  # second logout of the same token: no duplicate
    assert mongo_db["revoked_tokens"].count_documents({}) == 1


# ---- 6. Password policy & registration -------------------------------------------------------------


def _register(client, password, email="newuser@example.com", name="Grace Hopper"):
    return client.post("/api/v1/auth/register", json={"email": email, "password": password, "name": name})


@pytest.mark.parametrize(
    ("password", "reason"),
    [
        ("password1", "too common"),
        ("Qwerty123", "too common"),
        ("aaaaaaaa", "too simple"),
        ("lmnopqrs", "too simple"),
        ("87654321", "too common"),
        ("my-newuser-Secret9", "name or email"),
        ("GraceRocks2024", "name or email"),
    ],
)
def test_weak_passwords_are_rejected_with_a_reason(anon_client, password, reason):
    response = _register(anon_client, password)
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "weak_password"
    assert reason in response.json()["error"]["message"]


def test_strong_password_is_accepted(anon_client):
    assert _register(anon_client, "violet-harbor-42").status_code == 200


def test_breach_check_is_used_when_enabled(anon_client, settings_override, monkeypatch):
    from app.core import password_policy

    settings_override(password_breach_check=True)
    monkeypatch.setattr(password_policy, "is_breached", lambda pw, client=None: pw == "breached-but-long-1")
    assert _register(anon_client, "breached-but-long-1").json()["error"]["message"].startswith("This password appeared")
    assert _register(anon_client, "violet-harbor-42").status_code == 200


def test_hibp_lookup_uses_k_anonymity_and_fails_open():
    import hashlib

    from app.core.password_policy import is_breached

    digest = hashlib.sha1(b"hunter2-but-longer", usedforsecurity=False).hexdigest().upper()
    seen = {}

    def hit(request):
        seen["url"] = str(request.url)
        return httpx.Response(200, text=f"0000000000000000000000000000000000A:0\n{digest[5:]}:42\n")

    assert is_breached("hunter2-but-longer", client=httpx.Client(transport=httpx.MockTransport(hit))) is True
    assert seen["url"].endswith(digest[:5]) and digest[5:] not in seen["url"]  # only the prefix leaves
    miss = httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(200, text="ABC:3\n")))
    assert is_breached("something", client=miss) is False
    down = httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(503)))
    assert is_breached("something", client=down) is False


def test_register_conflict_message_does_not_confirm_the_account(anon_client):
    assert _register(anon_client, "violet-harbor-42").status_code == 200
    response = _register(anon_client, "another-good-one-7")
    assert response.status_code == 409
    assert "already exists" not in response.json()["error"]["message"]


# ---- 7. Rate limiting requires Redis in production -----------------------------------------------


def test_rate_limits_fail_closed_when_redis_is_required_and_down(
    auth_client, rate_limits_on, settings_override, monkeypatch
):
    from app.core import redis_client

    redis_client.override_redis(None)
    monkeypatch.setattr(redis_client, "_down_until", 10**12)
    settings_override(rate_limit_require_redis=True)
    response = auth_client.post("/api/v1/score", json={"text": "Save time on invoices today."})
    assert response.status_code == 503 and response.headers["Retry-After"] == "5"
    assert response.json()["error"]["details"] == {"component": "redis"}
    settings_override(rate_limit_require_redis=False)
    assert auth_client.post("/api/v1/score", json={"text": "Save time on invoices today."}).status_code == 200


def test_redis_required_defaults_to_production(settings_override):
    from app.core.config import get_settings

    assert get_settings().rate_limit_redis_required is False
    settings_override(app_env="production", debug=False)
    assert get_settings().rate_limit_redis_required is True


# ---- 8. Judge cost: shortlist only the top-K variants --------------------------------------------


def _controller_with_judge(replies):
    from app.services.optimization import OptimizationController
    from app.services.scoring import ScoringService
    from app.services.scoring.llm_judge_scorer import LLMJudgeScorer
    from app.tests.helpers import ScriptedProvider

    provider = ScriptedProvider(replies)
    controller = OptimizationController()
    controller.scoring = ScoringService(judge=LLMJudgeScorer(provider))
    return controller, provider


def test_only_top_k_variants_are_judged_per_iteration(settings_override):
    from app.tests.helpers import judge_json

    settings_override(judge_top_k=2)
    controller, provider = _controller_with_judge([judge_json(70)] * 50)
    request = OptimizeRequest(
        text=PAYLOAD["text"], max_iterations=2, variant_count=5, target_score=100, convergence_threshold=0
    )
    result = controller.optimize(request)
    judge_calls = sum(call["json_mode"] for call in provider.calls)
    assert judge_calls <= request.max_iterations * (2 + 1)  # top-2 + the final polished re-score
    assert result["best_variant"].score.engine == "hybrid"  # selection happens among judged variants
    heuristic_only = [v for v in result["variants"] if v.score.engine == "heuristic"]
    assert heuristic_only  # the long tail never cost an LLM call


def test_top_k_zero_judges_every_variant(settings_override):
    from app.tests.helpers import judge_json

    settings_override(judge_top_k=0)
    controller, _ = _controller_with_judge([judge_json(70)] * 50)
    result = controller.optimize(OptimizeRequest(text=PAYLOAD["text"], max_iterations=1, variant_count=3))
    assert all(v.score.engine == "hybrid" for v in result["variants"])


def test_shortlist_falls_back_to_all_variants_when_judge_fails(settings_override):
    settings_override(judge_top_k=2)
    controller, _ = _controller_with_judge(["nope"] * 50)
    result = controller.optimize(OptimizeRequest(text=PAYLOAD["text"], max_iterations=1, variant_count=3))
    assert result["best_variant"] is not None and result["best_variant"].score.engine == "heuristic"


# ---- 9. Offline mode is visible ----------------------------------------------------------------------


def test_offline_mode_notice_on_results_and_generation(auth_client):
    from app.core.notices import OFFLINE_PROVIDER_NOTICE

    job_id = auth_client.post("/api/v1/optimize", json=PAYLOAD).json()["job_id"]
    result = auth_client.get(f"/api/v1/jobs/{job_id}/result").json()
    assert result["provider"] == "local" and result["notices"] == [OFFLINE_PROVIDER_NOTICE]
    generated = auth_client.post("/api/v1/generate/text", json={"text": PAYLOAD["text"]}).json()
    assert generated["notices"] == [OFFLINE_PROVIDER_NOTICE]


def test_llm_results_have_no_offline_notice():
    from app.services.result_service import ResultService

    doc = {
        "_id": "j",
        "status": "completed",
        "variants": [{"id": "v1", "text": "x", "iteration": 0, "metadata": {"provider": "groq"}}],
        "iteration_history": [],
    }
    built = ResultService().build_job_result(doc)
    assert built.provider == "groq" and built.notices == []
    doc["variants"].append({"id": "v2", "text": "y", "iteration": 0, "metadata": {"provider": "local"}})
    assert ResultService().build_job_result(doc).provider == "mixed"
    assert ResultService().build_job_result({**doc, "variants": []}).provider is None
