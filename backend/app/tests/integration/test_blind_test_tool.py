import json

import pytest

from app.services.generation import generation_service
from app.services.optimization import optimization_controller as controller_module
from app.services.scoring import scoring_service
from app.tests.integration.test_evidence_loop import FakeWorld
from eval import blind_test


class Writer(FakeWorld):
    def _chat_completion(self, messages, **kwargs):
        if "expert marketing copywriter" in messages[0]["content"]:
            return json.dumps({"copy": "Plain rewrite."})
        return super()._chat_completion(messages, **kwargs)


@pytest.fixture
def built(tmp_path, monkeypatch):
    drafts = json.loads((blind_test.HERE / "drafts.json").read_text())[:4]
    texts = {d["text"] for d in drafts}
    writer = Writer(prefers=lambda a, b: a not in texts and b in texts and b != drafts[0]["text"])  # d01 stays as is
    monkeypatch.setattr(generation_service, "get_llm_provider", lambda: writer)
    monkeypatch.setattr("app.services.critic.critic_service.get_llm_provider", lambda: writer)
    monkeypatch.setattr(scoring_service, "get_judge_provider", lambda: writer)
    monkeypatch.setattr(controller_module, "get_judge_provider", lambda: writer)
    blind_test.build(tmp_path, drafts, writer)
    return tmp_path, drafts, writer


def _sheet(path):
    return blind_test.read_sheet(path / "sheet.csv")


def test_sheet_is_blind_and_skips_identical_pairs(built):
    path, _, _ = built
    rows, key = _sheet(path), json.loads((path / "key.json").read_text())
    assert set(rows[0]) == {"pair_id", "brief", "A", "B", "choice"}
    assert key["d01-1"]["identical"] and "d01-1" not in {r["pair_id"] for r in rows}
    assert len(key) == 8 and len(rows) == 7


def test_build_resumes_without_repeating_paid_work(built):
    path, drafts, writer = built
    before = len(writer.prompts_seen)
    blind_test.build(path, drafts, writer)
    assert len(writer.prompts_seen) == before


def test_scoring_counts_kept_drafts_as_not_won(built):
    path, _, _ = built
    key = json.loads((path / "key.json").read_text())
    rows = _sheet(path)
    for row in rows:
        row["choice"] = key[row["pair_id"]]["nisf"].lower()
    counts = blind_test.tally(key, [rows, rows])
    assert counts["draft"] == {"win": 6, "loss": 0, "tie": 2} and counts["plain"]["win"] == 8
    text, passed = blind_test.report(counts)
    assert "PASS" in text and not passed and "Only 8 comparisons" in text


def test_missing_answers_are_rejected(built):
    path, _, _ = built
    with pytest.raises(SystemExit, match="needs A, B or tie"):
        blind_test.tally(json.loads((path / "key.json").read_text()), [_sheet(path)])


def test_gates():
    assert blind_test.report({"draft": {"win": 70, "loss": 20, "tie": 10}, "plain": {"win": 70, "loss": 30, "tie": 0}})[
        1
    ]
    assert not blind_test.report(
        {"draft": {"win": 60, "loss": 40, "tie": 0}, "plain": {"win": 70, "loss": 30, "tie": 0}}
    )[1]
    text, passed = blind_test.report(
        {"draft": {"win": 70, "loss": 30, "tie": 0}, "plain": {"win": 48, "loss": 52, "tie": 0}}
    )
    assert not passed and "within chance" in text


def test_wilson_interval():
    low, high = blind_test.wilson(65, 100)
    assert low == pytest.approx(0.553, abs=0.002) and high == pytest.approx(0.736, abs=0.002)


def test_runs_with_failed_calls_are_not_measured(built, tmp_path):
    path, _, writer = built
    draft = json.loads((blind_test.HERE / "drafts.json").read_text())[5]
    answer = writer._chat_completion

    def limited(messages, **kwargs):
        if "compare two pieces" in messages[0]["content"]:
            raise ConnectionError("429")
        return answer(messages, **kwargs)

    writer._chat_completion = limited
    before = (path / "runs.jsonl").read_text()
    with pytest.raises(SystemExit, match="not saved"):
        blind_test.build(path, [draft], writer)
    assert (path / "runs.jsonl").read_text() == before


@pytest.mark.parametrize(("encoding", "delimiter"), [("utf-8-sig", ","), ("utf-8", ","), ("cp1252", ";")])
def test_sheets_resaved_by_excel_can_be_read(tmp_path, encoding, delimiter):
    path = tmp_path / "rater.csv"
    path.write_bytes(
        delimiter.join(["pair_id", "brief", "choice"]).encode(encoding)
        + f"\r\nd01-1{delimiter}Café{delimiter}A\r\n".encode(encoding.replace("-sig", ""))
    )
    row = blind_test.read_sheet(path)[0]
    assert row["pair_id"] == "d01-1" and row["choice"] == "A"


def test_an_outage_stops_with_a_message_and_keeps_finished_drafts(built):
    path, _, writer = built
    draft = json.loads((blind_test.HERE / "drafts.json").read_text())[5]

    def down(messages, **kwargs):
        raise ConnectionError("429 daily limit")

    writer._chat_completion = down
    writer.allow_fallback = False
    with pytest.raises(SystemExit, match="re-run later to resume"):
        blind_test.build(path, [draft], writer)
    assert len((path / "runs.jsonl").read_text().splitlines()) == 4
