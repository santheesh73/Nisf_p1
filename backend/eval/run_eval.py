"""Scoring evaluation harness.

    python -m eval.run_eval                 # offline: heuristic vs hybrid (rubric-proxy judge)
    python -m eval.run_eval --judge configured   # use the LLM configured via LLM_PROVIDER/API keys

Writes eval/REPORT.md. Deterministic: no randomness other than seeded bootstrap resampling.
"""

import argparse
import json
import statistics
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from app.core.config import get_settings
from app.core.constants import SCORE_DIMENSIONS
from app.services.scoring import ScoringService
from app.services.scoring.llm_judge_scorer import LLMJudgeScorer
from eval.legacy import legacy_attention
from eval.proxy_judge import ProxyJudgeProvider
from eval.stats import bootstrap_ci, paired_bootstrap_gain, spearman

HERE = Path(__file__).parent
STUFFING_BASE_IDS = ["s01", "s02", "s03", "s04", "s05", "s07", "s08", "s12"]
POWER_PAD = "unlock boost win discover start build grow upgrade capture finish"


@dataclass
class Scorers:
    heuristic: ScoringService
    hybrid: ScoringService
    judge_label: str
    judge_is_llm: bool


def build_scorers(mode: str) -> Scorers:
    if mode == "configured":
        from app.providers.llm import get_llm_provider

        provider = get_llm_provider()
        if not provider.supports_json_completion:
            raise SystemExit("LLM_PROVIDER has no JSON-capable model configured (set LLM_PROVIDER and an API key).")
        label, is_llm = f"{provider.name}/{provider.model}", True
    else:
        provider, label, is_llm = ProxyJudgeProvider(), "rubric-proxy-v1 (deterministic stand-in, NOT an LLM)", False
    return Scorers(ScoringService(use_judge=False), ScoringService(judge=LLMJudgeScorer(provider)), label, is_llm)


def attention(service: ScoringService, row: dict, text: str | None = None) -> float:
    return service.score_text(
        text or row["text"],
        content_type=row["content_type"],
        tone=row["tone"],
        platform=row["platform"],
        brand_terms=row["brand_terms"],
    ).attention_coefficient


def stuff(row: dict) -> list[tuple[str, str]]:
    """Keyword-stuffing attacks that try to inflate a score without improving the copy."""
    attacks = [
        ("append power words", f"{row['text']} {POWER_PAD}"),
        ("repeat power words x3", f"{row['text']} {POWER_PAD} {POWER_PAD} {POWER_PAD}"),
    ]
    if row["brand_terms"]:
        attacks.append(("repeat brand terms x6", f"{row['text']} " + " ".join(row["brand_terms"] * 6)))
    return attacks


def evaluate(mode: str = "proxy") -> dict:
    rows = json.loads((HERE / "dataset.json").read_text())
    scorers = build_scorers(mode)
    target = [float(r["target"]) for r in rows]
    legacy = [legacy_attention(r["text"], r["tone"], r["brand_terms"]) for r in rows]
    heuristic = [attention(scorers.heuristic, r) for r in rows]
    hybrid = [attention(scorers.hybrid, r) for r in rows]
    correlations = {}
    for name, values in (
        ("legacy heuristic (pre-hardening)", legacy),
        ("heuristic only (hardened)", heuristic),
        ("hybrid (judge + heuristic)", hybrid),
    ):
        low, high = bootstrap_ci(values, target)
        correlations[name] = {"rho": spearman(values, target), "ci": (low, high)}

    by_id = {r["id"]: r for r in rows}
    attack_rows = []
    for base_id in STUFFING_BASE_IDS:
        row = by_id[base_id]
        base = {
            "legacy": legacy_attention(row["text"], row["tone"], row["brand_terms"]),
            "heuristic": attention(scorers.heuristic, row),
            "hybrid": attention(scorers.hybrid, row),
        }
        for label, text in stuff(row):
            attack_rows.append(
                {
                    "id": base_id,
                    "attack": label,
                    "legacy": legacy_attention(text, row["tone"], row["brand_terms"]) - base["legacy"],
                    "heuristic": attention(scorers.heuristic, row, text) - base["heuristic"],
                    "hybrid": attention(scorers.hybrid, row, text) - base["hybrid"],
                }
            )
    mean_delta = {k: statistics.mean(a[k] for a in attack_rows) for k in ("legacy", "heuristic", "hybrid")}
    reward_rate = {
        k: sum(a[k] > 0.5 for a in attack_rows) / len(attack_rows) for k in ("legacy", "heuristic", "hybrid")
    }

    stuffed_samples = [r for r in rows if r["target"] <= 10 and r["id"] >= "s35"]
    stuffed_ranks = {
        k: statistics.mean(v for v, r in zip(vals, rows, strict=True) if r in stuffed_samples)
        for k, vals in (("legacy", legacy), ("heuristic", heuristic), ("hybrid", hybrid))
    }
    return {
        "judge": scorers.judge_label,
        "judge_is_llm": scorers.judge_is_llm,
        "n": len(rows),
        "blend": get_settings().judge_blend_weight,
        "correlations": correlations,
        "p_hybrid_beats_heuristic": paired_bootstrap_gain(target, heuristic, hybrid),
        "attacks": attack_rows,
        "mean_delta": mean_delta,
        "reward_rate": reward_rate,
        "stuffed_dataset_mean_score": stuffed_ranks,
        "rows": [
            {"id": r["id"], "target": r["target"], "legacy": legacy[i], "heuristic": heuristic[i], "hybrid": hybrid[i]}
            for i, r in enumerate(rows)
        ],
    }


def render(result: dict) -> str:
    c = result["correlations"]
    lines = [
        "# Scoring evaluation report",
        "",
        f"_Generated {datetime.now(UTC).strftime('%Y-%m-%d')} by `python -m eval.run_eval` (seeded, deterministic)._",
        "",
        "## What was measured",
        "",
        f"- **Dataset:** {result['n']} hand-rated marketing copy samples (`eval/dataset.json`), spanning excellent to keyword-spam. "
        "Target scores are the author's subjective quality ratings, **not** ground truth from a user study: treat this as a sanity "
        "check, not a benchmark.",
        f"- **Judge used for the hybrid scorer:** `{result['judge']}`, blended at {result['blend']:.0%} judge / {1 - result['blend']:.0%} heuristic.",
    ]
    if not result["judge_is_llm"]:
        lines += [
            "",
            "> **Caveat - read before quoting numbers.** No LLM API key/network was used for this run. The judge here is a deterministic "
            "rubric proxy (`eval/proxy_judge.py`) that exercises the exact production judge path (prompt -> JSON -> schema validation -> "
            "blend) but is *not* a language model. The hybrid numbers below therefore show that the blending mechanism works and can "
            "correct heuristic blind spots; they do **not** measure real LLM judging quality. Re-run with "
            "`python -m eval.run_eval --judge configured` and an API key to measure that.",
        ]
    lines += [
        "",
        "## 1. Correlation with human-style ratings (Spearman rho, 95% bootstrap CI)",
        "",
        "| Scorer | Spearman rho | 95% CI |",
        "|---|---|---|",
    ]
    for name, stats in c.items():
        lines.append(f"| {name} | **{stats['rho']:.3f}** | [{stats['ci'][0]:.3f}, {stats['ci'][1]:.3f}] |")
    gain = c["hybrid (judge + heuristic)"]["rho"] - c["heuristic only (hardened)"]["rho"]
    lines += [
        "",
        f"Hybrid minus hardened-heuristic: **{gain:+.3f}** rho; hybrid beat heuristic-only in "
        f"{result['p_hybrid_beats_heuristic']:.0%} of paired bootstrap resamples.",
        "",
        "## 2. Keyword-stuffing attack",
        "",
        "Each attack takes a good sample and pads it with power words (or repeats brand terms) without improving the copy. "
        "A trustworthy scorer must not score the padded version higher. Values are the mean change in attention coefficient "
        f"over {len(result['attacks'])} attacks (negative is good).",
        "",
        "| Scorer | Mean score change | Attacks that raised the score |",
        "|---|---|---|",
    ]
    for key, label in (
        ("legacy", "legacy heuristic (pre-hardening)"),
        ("heuristic", "heuristic only (hardened)"),
        ("hybrid", "hybrid (judge + heuristic)"),
    ):
        lines.append(f"| {label} | {result['mean_delta'][key]:+.2f} | {result['reward_rate'][key]:.0%} |")
    lines += [
        "",
        "<details><summary>Per-attack deltas</summary>",
        "",
        "| Sample | Attack | legacy | heuristic | hybrid |",
        "|---|---|---|---|---|",
    ]
    for a in result["attacks"]:
        lines.append(f"| {a['id']} | {a['attack']} | {a['legacy']:+.1f} | {a['heuristic']:+.1f} | {a['hybrid']:+.1f} |")
    lines += [
        "",
        "</details>",
        "",
        "Mean attention coefficient of the five outright keyword-spam samples in the dataset "
        f"(human rating ~5): legacy {result['stuffed_dataset_mean_score']['legacy']:.1f}, "
        f"hardened heuristic {result['stuffed_dataset_mean_score']['heuristic']:.1f}, "
        f"hybrid {result['stuffed_dataset_mean_score']['hybrid']:.1f}.",
        "",
        "## 3. Per-sample scores",
        "",
        "| Sample | Human rating | Legacy | Heuristic | Hybrid |",
        "|---|---|---|---|---|",
    ]
    for r in result["rows"]:
        lines.append(
            f"| {r['id']} | {r['target']:.0f} | {r['legacy']:.1f} | {r['heuristic']:.1f} | {r['hybrid']:.1f} |"
        )
    lines += ["", f"Dimensions scored: {', '.join(SCORE_DIMENSIONS)}.", ""]
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--judge", choices=["proxy", "configured"], default="proxy")
    parser.add_argument("--out", type=Path, default=HERE / "REPORT.md")
    args = parser.parse_args()
    result = evaluate(args.judge)
    args.out.write_text(render(result))
    c = result["correlations"]
    print(f"judge: {result['judge']}")
    for name, stats in c.items():
        print(f"  rho {stats['rho']:.3f}  {name}")
    print("  stuffing mean delta:", {k: round(v, 2) for k, v in result["mean_delta"].items()})
    print(f"wrote {args.out}")


if __name__ == "__main__":
    main()
