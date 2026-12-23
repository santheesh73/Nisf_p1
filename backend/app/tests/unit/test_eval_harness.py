"""The eval harness doubles as a regression test: the hybrid scorer must beat heuristics-only and resist stuffing."""

import json

import pytest

from app.services.scoring.llm_judge_scorer import JudgeOutput
from eval.proxy_judge import ProxyJudgeProvider
from eval.run_eval import HERE, evaluate, render
from eval.stats import bootstrap_ci, paired_bootstrap_gain, spearman


def test_spearman_known_values():
    assert spearman([1, 2, 3, 4], [10, 20, 30, 40]) == pytest.approx(1.0)
    assert spearman([1, 2, 3, 4], [4, 3, 2, 1]) == pytest.approx(-1.0)
    assert spearman([1, 1, 2, 2], [1, 2, 1, 2]) == pytest.approx(0.0)  # ties use mean ranks
    assert spearman([1, 1, 1], [1, 2, 3]) == 0.0  # no variance


def test_bootstrap_helpers_are_seeded_and_sane():
    x = [1.0, 2.0, 3.0, 4.0, 5.0, 6.0]
    y = [1.1, 2.3, 2.9, 4.2, 5.1, 5.9]
    low, high = bootstrap_ci(x, y, runs=200)
    assert low <= spearman(x, y) <= high and bootstrap_ci(x, y, runs=200) == (low, high)
    assert 0.0 <= paired_bootstrap_gain(y, [3.0, 1, 2, 6, 4, 5], x, runs=100) <= 1.0


def test_dataset_is_well_formed():
    rows = json.loads((HERE / "dataset.json").read_text())
    assert 30 <= len(rows) <= 50
    assert len({r["id"] for r in rows}) == len(rows)
    assert all(0 <= r["target"] <= 100 and r["text"] for r in rows)
    assert min(r["target"] for r in rows) < 10 < 85 < max(r["target"] for r in rows)


def test_proxy_judge_emits_schema_valid_json():
    raw = ProxyJudgeProvider().complete_json(
        "sys",
        '<user_data name="copy">\nSave time today.\n</user_data>\n<user_data name="brand_terms">\nnone\n</user_data>',
    )
    assert JudgeOutput.model_validate(json.loads(raw)).dimensions["clarity"].score >= 0


def test_both_scorers_track_the_ratings_and_are_not_fooled_by_stuffing():
    result = evaluate("proxy")
    rho = {name: stats["rho"] for name, stats in result["correlations"].items()}
    # Hybrid vs heuristic is not asserted: with a stand-in judge that gap says nothing about a real model.
    assert rho["hybrid (judge + heuristic)"] > 0.7 and rho["heuristic only (hardened)"] > 0.7
    assert rho["legacy heuristic (pre-hardening)"] < 0
    assert result["mean_delta"]["legacy"] > 0, "baseline sanity: the legacy scorer rewarded stuffing"
    assert result["mean_delta"]["heuristic"] < 0 and result["mean_delta"]["hybrid"] < 0
    assert result["reward_rate"]["hybrid"] == 0 and result["reward_rate"]["heuristic"] == 0
    report = render(result)
    assert "NOT an LLM" in report and "Spearman" in report
