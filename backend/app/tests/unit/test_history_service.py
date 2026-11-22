from app.services.history_service import HistoryService


def _job(job_id: str, created: str, **extra) -> dict:
    return {"_id": job_id, "status": "queued", "created_at": created, **extra}


def test_history_service_returns_empty_history():
    assert HistoryService().list_jobs() == {"items": [], "count": 0}


def test_history_service_builds_completed_job_preview(mongo_db):
    mongo_db["optimization_jobs"].insert_many(
        [
            _job(
                "job-1",
                "2026-05-06T10:00:00Z",
                status="completed",
                input={"content_type": "ad_copy", "tone": "persuasive", "platform": "instagram"},
                updated_at="2026-05-06T10:02:00Z",
                completed_at="2026-05-06T10:02:00Z",
                best_variant_id="v2",
                scores={"attention_coefficient": 86.5},
                variants=[
                    {"id": "v1", "text": "First variant", "scores": {"attention_coefficient": 70}},
                    {"id": "v2", "text": "Best variant text for history", "scores": {"attention_coefficient": 86.5}},
                ],
            ),
            _job(
                "job-other", "2026-05-06T11:00:00Z", status="failed", input={"content_type": "email", "platform": "web"}
            ),
        ]
    )

    result = HistoryService().list_jobs(limit=20, status="completed", content_type="ad_copy", platform="instagram")

    assert result["count"] == 1
    item = result["items"][0]
    assert item["job_id"] == "job-1"
    assert item["attention_coefficient"] == 86.5
    assert item["best_variant_preview"] == "Best variant text for history"


def test_history_service_scopes_to_user_and_orders_newest_first(mongo_db):
    mongo_db["optimization_jobs"].insert_many(
        [
            _job("a", "2026-01-01", user_id="u1"),
            _job("b", "2026-01-03", user_id="u1"),
            _job("c", "2026-01-02", user_id="u2"),
        ]
    )
    result = HistoryService().list_jobs(user_id="u1")
    assert [item["job_id"] for item in result["items"]] == ["b", "a"]


def test_history_service_clamps_limit(mongo_db):
    mongo_db["optimization_jobs"].insert_many([_job(f"job-{index}", f"{index:04d}") for index in range(150)])
    assert HistoryService().list_jobs(limit=500)["count"] == 100


def test_history_preview_truncates_long_text(mongo_db):
    mongo_db["optimization_jobs"].insert_one(_job("long", "1", best_variant={"content": "word " * 100}))
    preview = HistoryService().list_jobs()["items"][0]["best_variant_preview"]
    assert preview.endswith("...") and len(preview) == 160
