"""Blind human test: does NISF beat (a) the user's own draft and (b) one plain LLM prompt?

    python -m eval.blind_test build --out blind            # needs a real LLM; resumable
    # give blind/sheet.csv to raters, who fill in the `choice` column with A, B or tie
    python -m eval.blind_test score --out blind rater1.csv rater2.csv

Raters must not see key.json. Gates: people pick NISF over the draft in >= 65% of all comparisons (ties
and "NISF kept the draft" count against it), and over the plain prompt more often than the reverse.
"""

import argparse
import csv
import io
import json
import math
import random
import sys
from pathlib import Path

from app.core.llm_usage import track_usage
from app.core.prompting import DATA_NOTICE, wrap_data
from app.providers.llm import get_llm_provider
from app.providers.llm.base_llm_provider import BaseLLMProvider
from app.schemas.optimize_schema import OptimizeRequest
from app.services.optimization import OptimizationController

HERE = Path(__file__).parent
VERSUS_DRAFT_GATE = 0.65
MIN_COMPARISONS = 100
PLAIN_SYSTEM = (
    "You are an expert marketing copywriter. " + DATA_NOTICE + ' Return JSON only: {"copy": "<improved copy>"}.'
)


def plain_rewrite(provider: BaseLLMProvider, row: dict) -> str:
    """The baseline NISF has to justify its cost against: the same model, asked once."""
    user = (
        f"Improve this {row['content_type']} for {row['platform']} in a {row['tone']} tone. Use only facts given.\n"
        f"{wrap_data('copy', row['text'])}\n{wrap_data('brief', row['brief'])}"
    )
    raw = provider.complete_json(PLAIN_SYSTEM, user, purpose="baseline")
    return str(json.loads(raw or "{}")["copy"]).strip()


def run_draft(row: dict, request: OptimizeRequest, provider: BaseLLMProvider) -> dict:
    with track_usage() as usage:
        result = OptimizationController().optimize(request)
    if provider.name != "local" and "local" in {variant.source for variant in result["variants"]}:
        raise RuntimeError("the LLM failed and templates were used")
    return {
        "id": row["id"],
        "brief": row["brief"],
        "draft": row["text"],
        "nisf": result["best_variant"].content,
        "plain": plain_rewrite(provider, row),
        "usage": usage.summary(),
    }


def build(out: Path, drafts: list[dict], provider: BaseLLMProvider, seed: int = 20) -> None:
    out.mkdir(parents=True, exist_ok=True)
    runs_path = out / "runs.jsonl"
    done = {}
    if runs_path.exists():
        done = {run["id"]: run for run in map(json.loads, runs_path.read_text(encoding="utf-8").splitlines())}
    for row in drafts:
        if row["id"] in done:
            continue
        request = OptimizeRequest(**{key: value for key, value in row.items() if key != "id"})
        try:
            run = run_draft(row, request, provider)
        except Exception as exc:
            raise SystemExit(
                f"{row['id']}: stopped, not saved ({type(exc).__name__}: {exc}). "
                "If this is a rate or daily limit, re-run later to resume."
            ) from exc
        if run["usage"]["failed_calls"]:
            # Failed judging falls back to rules, so this would not be measuring the real loop.
            raise SystemExit(
                f"{row['id']}: {run['usage']['failed_calls']} LLM calls failed (rate limit or quota?); not saved. "
                "Set LLM_REQUESTS_PER_MINUTE or wait for the quota, then re-run to resume."
            )
        with runs_path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(run, ensure_ascii=False) + "\n")
        done[row["id"]] = run
        print(f"{row['id']}: {run['usage']['calls']} calls, cost {run['usage']['cost_usd']}", flush=True)

    rng = random.Random(seed)
    pairs, key = [], {}
    for row in drafts:
        run = done[row["id"]]
        for rival in ("draft", "plain"):
            pair_id = f"{row['id']}-{'1' if rival == 'draft' else '2'}"
            identical = run["nisf"] == run[rival]
            nisf_side = rng.choice("AB")
            key[pair_id] = {"rival": rival, "nisf": nisf_side, "identical": identical}
            if not identical:
                a, b = (run["nisf"], run[rival]) if nisf_side == "A" else (run[rival], run["nisf"])
                pairs.append({"pair_id": pair_id, "brief": run["brief"], "A": a, "B": b, "choice": ""})
    rng.shuffle(pairs)
    with (out / "sheet.csv").open("w", newline="", encoding="utf-8-sig") as handle:
        writer = csv.DictWriter(handle, ["pair_id", "brief", "A", "B", "choice"])
        writer.writeheader()
        writer.writerows(pairs)
    (out / "key.json").write_text(json.dumps(key, indent=1), encoding="utf-8")
    print(f"wrote {out / 'sheet.csv'} ({len(pairs)} pairs to rate)")


def read_sheet(path: Path) -> list[dict]:
    """Read a filled-in sheet, including ones re-saved by Excel (BOM, local encoding, ';' separators)."""
    raw = path.read_bytes()
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = raw.decode("cp1252", errors="replace")  # only pair_id and choice matter, and both are ASCII
    delimiter = ";" if text.partition("\n")[0].count(";") > text.partition("\n")[0].count(",") else ","
    return list(csv.DictReader(io.StringIO(text, newline=""), delimiter=delimiter))


def wilson(wins: int, n: int, z: float = 1.96) -> tuple[float, float]:
    if n == 0:
        return 0.0, 1.0
    p = wins / n
    centre = p + z * z / (2 * n)
    spread = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return (centre - spread) / (1 + z * z / n), (centre + spread) / (1 + z * z / n)


def tally(key: dict, sheets: list[list[dict]]) -> dict[str, dict[str, int]]:
    counts = {rival: {"win": 0, "loss": 0, "tie": 0} for rival in ("draft", "plain")}
    for number, sheet in enumerate(sheets, start=1):
        choices = {row["pair_id"]: (row.get("choice") or "").strip().upper() for row in sheet}
        for pair_id, answer in key.items():
            choice = "TIE" if answer["identical"] else choices.get(pair_id, "")
            if choice not in {"A", "B", "TIE"}:
                raise SystemExit(f"rater {number}: pair {pair_id} needs A, B or tie (got {choice!r}).")
            outcome = "tie" if choice == "TIE" else "win" if choice == answer["nisf"] else "loss"
            counts[answer["rival"]][outcome] += 1
    return counts


def report(counts: dict[str, dict[str, int]]) -> tuple[str, bool]:
    draft, plain = counts["draft"], counts["plain"]
    n = sum(draft.values())
    rate = draft["win"] / n
    low, high = wilson(draft["win"], n)
    beats_draft = rate >= VERSUS_DRAFT_GATE
    beats_plain = plain["win"] > plain["loss"]
    p_low, p_high = wilson(plain["win"], plain["win"] + plain["loss"])
    lines = [
        f"vs draft:        {draft}  NISF chosen {rate:.0%} of {n} (95% CI {low:.0%}-{high:.0%})  "
        f"gate {VERSUS_DRAFT_GATE:.0%}: {'PASS' if beats_draft else 'FAIL'}",
        f"vs plain prompt: {plain}  wins/decided 95% CI {p_low:.0%}-{p_high:.0%}  "
        f"gate more wins than losses: {'PASS' if beats_plain else 'FAIL'}",
    ]
    if n < MIN_COMPARISONS:
        lines.append(f"Only {n} comparisons: get at least {MIN_COMPARISONS} (more raters) before deciding.")
    if p_low <= 0.5 <= p_high:
        lines.append("The plain-prompt result is within chance: the loop has not yet shown it is worth its cost.")
    return "\n".join(lines), beats_draft and beats_plain and n >= MIN_COMPARISONS


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=["build", "score"])
    parser.add_argument("sheets", nargs="*", type=Path, help="score: filled-in copies of sheet.csv, one per rater")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--drafts", type=Path, default=HERE / "drafts.json")
    parser.add_argument("--limit", type=int, help="build: only the first N drafts")
    args = parser.parse_args()
    if args.command == "build":
        provider = get_llm_provider()
        if not provider.supports_json_completion:
            raise SystemExit("Set LLM_PROVIDER and its API key: templates are not worth a rater's time.")
        build(args.out, json.loads(args.drafts.read_text(encoding="utf-8"))[: args.limit], provider)
        return
    if not args.sheets:
        parser.error("score needs at least one filled-in sheet")
    sheets = [read_sheet(path) for path in args.sheets]
    text, passed = report(tally(json.loads((args.out / "key.json").read_text(encoding="utf-8")), sheets))
    print(text)
    sys.exit(0 if passed else 1)


if __name__ == "__main__":
    main()
