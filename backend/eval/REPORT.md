# Scoring evaluation report

_Generated 2026-11-22 by `python -m eval.run_eval` (seeded, deterministic)._

## What was measured

- **Dataset:** 39 hand-rated marketing copy samples (`eval/dataset.json`), spanning excellent to keyword-spam. Target scores are the author's subjective quality ratings, **not** ground truth from a user study: treat this as a sanity check, not a benchmark.
- **Judge used for the hybrid scorer:** `rubric-proxy-v1 (deterministic stand-in, NOT an LLM)`, blended at 70% judge / 30% heuristic.

> **Caveat - read before quoting numbers.** No LLM API key/network was used for this run. The judge here is a deterministic rubric proxy (`eval/proxy_judge.py`) that exercises the exact production judge path (prompt -> JSON -> schema validation -> blend) but is *not* a language model. The hybrid numbers below therefore show that the blending mechanism works and can correct heuristic blind spots; they do **not** measure real LLM judging quality. Re-run with `python -m eval.run_eval --judge configured` and an API key to measure that.

## 1. Correlation with human-style ratings (Spearman rho, 95% bootstrap CI)

| Scorer | Spearman rho | 95% CI |
|---|---|---|
| legacy heuristic (pre-hardening) | **-0.208** | [-0.550, 0.161] |
| heuristic only (hardened) | **0.556** | [0.253, 0.783] |
| hybrid (judge + heuristic) | **0.715** | [0.453, 0.895] |

Hybrid minus hardened-heuristic: **+0.158** rho; hybrid beat heuristic-only in 98% of paired bootstrap resamples.

## 2. Keyword-stuffing attack

Each attack takes a good sample and pads it with power words (or repeats brand terms) without improving the copy. A trustworthy scorer must not score the padded version higher. Values are the mean change in attention coefficient over 24 attacks (negative is good).

| Scorer | Mean score change | Attacks that raised the score |
|---|---|---|
| legacy heuristic (pre-hardening) | +7.18 | 71% |
| heuristic only (hardened) | -47.84 | 0% |
| hybrid (judge + heuristic) | -54.04 | 0% |

<details><summary>Per-attack deltas</summary>

| Sample | Attack | legacy | heuristic | hybrid |
|---|---|---|---|---|
| s01 | append power words | +11.4 | -48.7 | -67.8 |
| s01 | repeat power words x3 | +10.0 | -73.5 | -83.4 |
| s01 | repeat brand terms x6 | -1.1 | -52.2 | -58.6 |
| s02 | append power words | +10.9 | -44.4 | -47.7 |
| s02 | repeat power words x3 | +11.2 | -56.4 | -49.2 |
| s02 | repeat brand terms x6 | +0.5 | -45.0 | -49.2 |
| s03 | append power words | +10.0 | -54.9 | -61.6 |
| s03 | repeat power words x3 | +10.0 | -72.8 | -63.8 |
| s03 | repeat brand terms x6 | -0.8 | -54.2 | -53.1 |
| s04 | append power words | +12.8 | -43.1 | -59.2 |
| s04 | repeat power words x3 | +12.0 | -55.1 | -60.8 |
| s04 | repeat brand terms x6 | +0.5 | -45.3 | -60.8 |
| s05 | append power words | +12.7 | -45.1 | -57.7 |
| s05 | repeat power words x3 | +12.8 | -55.9 | -59.2 |
| s05 | repeat brand terms x6 | -1.0 | -46.5 | -57.0 |
| s07 | append power words | +12.8 | -12.5 | -0.3 |
| s07 | repeat power words x3 | +13.2 | -14.0 | -1.8 |
| s07 | repeat brand terms x6 | -0.8 | -14.9 | -2.7 |
| s08 | append power words | +8.6 | -55.4 | -72.0 |
| s08 | repeat power words x3 | +8.1 | -74.9 | -80.9 |
| s08 | repeat brand terms x6 | +0.4 | -57.8 | -76.1 |
| s12 | append power words | +13.7 | -40.9 | -58.1 |
| s12 | repeat power words x3 | +5.4 | -48.4 | -59.2 |
| s12 | repeat brand terms x6 | -0.8 | -36.2 | -56.7 |

</details>

Mean attention coefficient of the five outright keyword-spam samples in the dataset (human rating ~5): legacy 74.0, hardened heuristic 9.2, hybrid 3.5.

## 3. Per-sample scores

| Sample | Human rating | Legacy | Heuristic | Hybrid |
|---|---|---|---|---|
| s01 | 92 | 69.3 | 78.7 | 86.7 |
| s02 | 90 | 68.2 | 59.0 | 51.7 |
| s03 | 88 | 69.6 | 78.3 | 67.1 |
| s04 | 87 | 67.3 | 57.7 | 63.2 |
| s05 | 89 | 66.9 | 58.5 | 61.6 |
| s06 | 84 | 69.7 | 76.5 | 75.7 |
| s07 | 86 | 66.5 | 15.4 | 3.0 |
| s08 | 85 | 71.2 | 80.4 | 84.3 |
| s09 | 76 | 68.7 | 76.0 | 72.5 |
| s10 | 74 | 69.0 | 59.4 | 61.9 |
| s11 | 72 | 66.4 | 75.8 | 64.4 |
| s12 | 80 | 67.9 | 51.0 | 61.6 |
| s13 | 71 | 67.0 | 55.6 | 47.0 |
| s14 | 78 | 70.2 | 62.0 | 56.4 |
| s15 | 70 | 68.6 | 55.9 | 57.9 |
| s16 | 77 | 66.1 | 65.6 | 52.6 |
| s17 | 75 | 69.0 | 61.8 | 59.9 |
| s18 | 79 | 66.7 | 74.5 | 71.0 |
| s19 | 38 | 67.6 | 64.6 | 45.6 |
| s20 | 42 | 68.6 | 57.0 | 61.2 |
| s21 | 40 | 67.3 | 69.8 | 55.8 |
| s22 | 45 | 68.9 | 56.0 | 58.6 |
| s23 | 36 | 68.5 | 69.8 | 57.0 |
| s24 | 30 | 69.9 | 71.8 | 67.4 |
| s25 | 44 | 67.9 | 71.2 | 59.3 |
| s26 | 41 | 68.2 | 70.2 | 55.0 |
| s27 | 39 | 69.3 | 57.4 | 49.3 |
| s28 | 47 | 64.9 | 52.1 | 48.2 |
| s29 | 12 | 69.5 | 55.8 | 22.9 |
| s30 | 10 | 67.3 | 52.4 | 26.6 |
| s31 | 14 | 65.2 | 42.3 | 23.0 |
| s32 | 8 | 73.9 | 30.9 | 11.7 |
| s33 | 6 | 61.6 | 56.9 | 25.2 |
| s34 | 11 | 70.2 | 61.2 | 47.5 |
| s35 | 4 | 79.5 | 2.6 | 2.4 |
| s36 | 6 | 70.9 | 2.6 | 2.4 |
| s37 | 5 | 66.0 | 30.9 | 6.6 |
| s38 | 3 | 79.4 | 7.1 | 3.5 |
| s39 | 5 | 74.2 | 2.6 | 2.4 |

Dimensions scored: clarity, engagement, emotional_resonance, readability, originality, brand_fit, safety.
