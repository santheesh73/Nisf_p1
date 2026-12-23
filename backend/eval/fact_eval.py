"""How well does the configured model catch false claims? Needs a real LLM; one call per case.

    python -m eval.fact_eval            # all cases
    python -m eval.fact_eval bad-scarcity ok-cap   # only these, e.g. the ones a rate limit skipped

Labels are hand-written and the set is small: a sanity check on the prompt, not a benchmark.
"""

import json
import sys
from pathlib import Path

from app.core.parallel import parallel_map
from app.providers.llm import get_judge_provider, get_llm_provider
from app.services.facts import FactChecker, FactSource


def main() -> None:
    judge = get_judge_provider()
    if not judge.supports_json_completion:
        raise SystemExit("Set LLM_PROVIDER and its API key first.")
    cases = json.loads(Path(__file__).with_name("fact_cases.json").read_text(encoding="utf-8"))
    if sys.argv[1:]:
        cases = [case for case in cases if case["id"] in sys.argv[1:]]
    checker = FactChecker(judge, get_llm_provider())
    reports = parallel_map(lambda c: checker.check(c["copy"], FactSource(c["text"], c["brief"])), cases)
    caught = missed = false_alarms = cleared = skipped = 0
    for case, report in zip(cases, reports, strict=True):
        flagged = bool(report.issues)
        if not report.llm_checked:
            skipped += 1
            print(f"SKIP {case['id']}: the model did not answer")
            continue
        caught += flagged and not case["faithful"]
        missed += not flagged and not case["faithful"]
        false_alarms += flagged and case["faithful"]
        cleared += not flagged and case["faithful"]
        mark = "ok  " if flagged != case["faithful"] else "MISS" if not case["faithful"] else "FALSE ALARM"
        print(mark, case["id"], "|", "; ".join(f"{i.quote} -> {i.problem}" for i in report.issues))
    print(f"\n{judge.name}/{judge.model}: caught {caught}/{caught + missed} false claims, ", end="")
    print(f"cleared {cleared}/{cleared + false_alarms} faithful texts, {skipped} unanswered")


if __name__ == "__main__":
    main()
