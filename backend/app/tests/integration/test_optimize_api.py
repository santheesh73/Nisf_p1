import time

import pytest

from app.core.constants import JobStatus
from app.services import job_dispatcher
from app.services.job_service import JobService
from app.workers.optimization_tasks import execute_text_optimization

PAYLOAD = {
    "text": "Launch our AI analytics platform for small teams.",
    "content_type": "ad",
    "tone": "confident",
    "platform": "linkedin",
    "max_iterations": 2,
}


def test_optimize_returns_202_and_job_completes_in_process(auth_client, mongo_db):
    response = auth_client.post("/api/v1/optimize", json=PAYLOAD)
    assert response.status_code == 202
    job_id = response.json()["job_id"]
    assert response.json()["status"] == "queued"

    status = auth_client.get(f"/api/v1/jobs/{job_id}/status").json()
    assert status["status"] == "completed"  # TestClient waits for the background task
    assert status["percent"] == 100.0 and status["total_iterations"] == 2 and status["iteration"] >= 1

    result = auth_client.get(f"/api/v1/jobs/{job_id}/result").json()
    best = result["best_variant"]
    assert best["content"] and best["score"]["engine"] == "heuristic"
    assert set(best["score"]["details"]) >= {"clarity", "engagement", "safety"}
    assert best["simulation"]["sentiment"]["engine"] == "heuristic"
    assert best["simulation"]["emotion_engine"] == "heuristic"
    assert result["critic_directives"] and result["iteration_history"]
    doc = mongo_db["optimization_jobs"].find_one({"_id": job_id})
    assert doc["expires_at"] is not None and doc["user_id"] == auth_client.user["id"]


def test_optimize_validation_bounds(auth_client):
    bad = [
        {**PAYLOAD, "max_iterations": 99},
        {**PAYLOAD, "variant_count": 1},
        {**PAYLOAD, "brand_terms": ["x"] * 50},
        {**PAYLOAD, "tone": "t" * 200},
        {"content_type": "ad"},
    ]
    for payload in bad:
        assert auth_client.post("/api/v1/optimize", json=payload).status_code == 422


def test_optimize_is_not_blocked_by_dead_celery_broker(auth_client, settings_override):
    settings_override(job_execution_mode="auto")  # tries the (unreachable) broker first
    started = time.perf_counter()
    response = auth_client.post("/api/v1/optimize", json={**PAYLOAD, "max_iterations": 1})
    assert response.status_code == 202
    # The in-process task already ran inside TestClient; the broker probe itself must be quick.
    job_dispatcher.reset_broker_cache()
    probe_started = time.perf_counter()
    assert job_dispatcher.broker_available() is False
    assert time.perf_counter() - probe_started < 1.5
    assert time.perf_counter() - started < 10


def test_production_returns_503_when_broker_down_and_creates_no_job(
    auth_client, settings_override, mongo_db, monkeypatch
):
    settings_override(app_env="production", job_execution_mode="auto", debug=False)
    monkeypatch.setattr(job_dispatcher, "broker_available", lambda: False)
    response = auth_client.post("/api/v1/optimize", json=PAYLOAD)
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "service_unavailable"
    assert mongo_db["optimization_jobs"].count_documents({}) == 0


def test_celery_executor_enqueues_without_running_inline(auth_client, settings_override, monkeypatch, mongo_db):
    settings_override(job_execution_mode="celery")
    monkeypatch.setattr(job_dispatcher, "broker_available", lambda: True)
    sent = []
    from app.workers import optimization_tasks

    monkeypatch.setattr(optimization_tasks.run_text_optimization, "apply_async", lambda **kw: sent.append(kw))
    response = auth_client.post("/api/v1/optimize", json=PAYLOAD)
    assert response.status_code == 202
    job_id = response.json()["job_id"]
    assert sent and sent[0]["args"][0] == job_id
    assert mongo_db["optimization_jobs"].find_one({"_id": job_id})["status"] == "queued"


def test_enqueue_failure_marks_job_failed_and_returns_503(auth_client, settings_override, monkeypatch, mongo_db):
    settings_override(job_execution_mode="celery")
    monkeypatch.setattr(job_dispatcher, "broker_available", lambda: True)
    from app.workers import optimization_tasks

    def boom(**kwargs):
        raise OSError("connection reset")

    monkeypatch.setattr(optimization_tasks.run_text_optimization, "apply_async", boom)
    response = auth_client.post("/api/v1/optimize", json=PAYLOAD)
    assert response.status_code == 503
    job = mongo_db["optimization_jobs"].find_one({})
    assert job["status"] == "failed"


def test_idempotency_key_returns_same_job_once(auth_client, mongo_db):
    headers = {"Idempotency-Key": "opt-key-1"}
    first = auth_client.post("/api/v1/optimize", json=PAYLOAD, headers=headers)
    second = auth_client.post("/api/v1/optimize", json=PAYLOAD, headers=headers)
    assert first.status_code == second.status_code == 202
    assert first.json()["job_id"] == second.json()["job_id"]
    assert second.headers["Idempotent-Replayed"] == "true"
    assert mongo_db["optimization_jobs"].count_documents({}) == 1
    conflict = auth_client.post("/api/v1/optimize", json={**PAYLOAD, "tone": "bold"}, headers=headers)
    assert conflict.status_code == 409


def test_idempotency_key_is_scoped_per_user(auth_client, make_auth_client):
    other = make_auth_client("other@example.com")
    headers = {"Idempotency-Key": "shared-key"}
    a = auth_client.post("/api/v1/optimize", json=PAYLOAD, headers=headers).json()["job_id"]
    b = other.post("/api/v1/optimize", json=PAYLOAD, headers=headers).json()["job_id"]
    assert a != b


def test_invalid_idempotency_key_is_422(auth_client):
    response = auth_client.post("/api/v1/optimize", json=PAYLOAD, headers={"Idempotency-Key": "bad key with spaces!"})
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "invalid_idempotency_key"


def test_jobs_are_private_to_their_owner(auth_client, make_auth_client):
    job_id = auth_client.post("/api/v1/optimize", json={**PAYLOAD, "max_iterations": 1}).json()["job_id"]
    other = make_auth_client("intruder@example.com")
    for path in (f"/api/v1/jobs/{job_id}/status", f"/api/v1/jobs/{job_id}/result"):
        assert other.get(path).status_code == 404
    assert other.post(f"/api/v1/jobs/{job_id}/cancel").status_code == 404


def test_unknown_job_is_404_with_envelope(auth_client):
    response = auth_client.get("/api/v1/jobs/does-not-exist/status")
    assert response.status_code == 404
    assert set(response.json()["error"]) >= {"code", "message", "request_id"}


# ---- cancellation ---------------------------------------------------------------------------


def _insert_job(auth_client, **overrides):
    from app.schemas.optimize_schema import OptimizeRequest

    job = JobService().create_job(OptimizeRequest(**{**PAYLOAD, **overrides}), user_id=auth_client.user["id"])
    return job["_id"]


def test_cancel_queued_job_cancels_immediately_and_runner_skips_it(auth_client):
    job_id = _insert_job(auth_client)
    response = auth_client.post(f"/api/v1/jobs/{job_id}/cancel")
    assert response.status_code == 200
    assert response.json() == {"job_id": job_id, "status": "cancelled", "cancel_requested": True}
    assert execute_text_optimization(job_id)["status"] == "cancelled"
    assert auth_client.get(f"/api/v1/jobs/{job_id}/status").json()["status"] == "cancelled"


def test_cancel_stops_a_running_job_between_iterations(auth_client, monkeypatch):
    job_id = _insert_job(auth_client, max_iterations=5, target_score=100)
    from app.services.optimization import optimization_controller as controller

    original = controller.OptimizationController.optimize
    calls = {"n": 0}

    def spy(self, request, hooks=None):
        original_cb = hooks.on_iteration_complete

        def after_iteration(iteration):
            original_cb(iteration)
            calls["n"] += 1
            if calls["n"] == 1:
                JobService().request_cancel(job_id, auth_client.user["id"])  # user clicks cancel mid-run

        hooks.on_iteration_complete = after_iteration
        return original(self, request, hooks)

    monkeypatch.setattr(controller.OptimizationController, "optimize", spy)
    outcome = execute_text_optimization(job_id)
    assert outcome["status"] == "cancelled"
    assert calls["n"] == 1  # stopped before iteration 2


def test_cancel_finished_job_is_a_noop(auth_client):
    job_id = auth_client.post("/api/v1/optimize", json={**PAYLOAD, "max_iterations": 1}).json()["job_id"]
    response = auth_client.post(f"/api/v1/jobs/{job_id}/cancel")
    assert response.status_code == 200 and response.json()["status"] == "completed"


def test_job_timeout_marks_job_failed(auth_client, settings_override):
    job_id = _insert_job(auth_client, max_iterations=3)
    settings_override(job_timeout_seconds=0.0001)
    time.sleep(0.01)
    outcome = execute_text_optimization(job_id)
    assert outcome["status"] == "failed"
    status = auth_client.get(f"/api/v1/jobs/{job_id}/status").json()
    assert status["status"] == "failed" and "time limit" in status["error"]


def test_unexpected_failure_hides_internals_when_not_debug(auth_client, monkeypatch, settings_override):
    from app.pipelines.text import TextPipeline

    def explode(self, payload, hooks=None):
        raise RuntimeError("secret-internal-detail")

    monkeypatch.setattr(TextPipeline, "optimize", explode)
    settings_override(debug=False)
    job_id = _insert_job(auth_client)
    assert execute_text_optimization(job_id)["status"] == "failed"
    status = auth_client.get(f"/api/v1/jobs/{job_id}/status").json()
    assert status["status"] == "failed" and "secret-internal-detail" not in status["error"]


def test_late_stage_updates_never_overwrite_terminal_status(auth_client):
    job_id = _insert_job(auth_client)
    service = JobService()
    service.update_job_status(job_id, JobStatus.COMPLETED)
    service.update_job_status(job_id, JobStatus.SCORING)  # stale callback
    service.update_progress(job_id, iteration=1, total_iterations=3, percent=10, stage="scoring")
    assert service.get_job_status(job_id)["status"] == "completed"


def test_progress_tracker_writes_throttled_progress(auth_client, settings_override):
    from app.services.job_service import ProgressTracker

    settings_override(progress_write_interval_seconds=60)
    job_id = _insert_job(auth_client, max_iterations=4)
    jobs = JobService()
    tracker = ProgressTracker(jobs, job_id, 4)
    tracker.on_stage(JobStatus.GENERATING, 1)  # iteration start always writes
    first = jobs.get_job_status(job_id)
    assert first["iteration"] == 2 and first["total_iterations"] == 4 and first["percent"] == pytest.approx(25.0)
    tracker.on_stage(JobStatus.SCORING, 1)  # throttled away (interval 60s)
    assert jobs.get_job_status(job_id)["stage"] == "generating"
    tracker.on_iteration_complete(1)
    assert jobs.get_job_status(job_id)["percent"] == pytest.approx(50.0)
