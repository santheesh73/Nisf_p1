# Architecture

NISF is an iterative marketing-copy optimiser: it generates copy variants, checks them, simulates audience
response, scores them, picks the best and feeds critic directives back into the next round.

```
React SPA ──(same-origin /api, httpOnly cookie + CSRF)──▶ FastAPI ──▶ MongoDB (users, jobs, feedback, templates)
                                                            │  └────▶ Redis (rate limits, judge cache, Celery broker)
                                                            └─ 202 + job_id ─▶ Celery worker (or in-process in local mode)
```

## Backend layout (`backend/app`)

| Package | Responsibility |
|---|---|
| `api/v1` | Thin routers: auth, optimize, jobs (+cancel), score, generate, history, feedback, templates, health |
| `core` | Typed `Settings`, auth (bcrypt/JWT/CSRF), rate limiting, middleware (request id, body limit), error envelope, logging context |
| `repositories` | The only code touching Mongo collections (users, jobs, feedback, templates, idempotency) |
| `services` | Business logic: generation, safety, simulation, scoring, critic, optimisation controller, jobs, idempotency, dispatcher |
| `providers/llm` | `BaseLLMProvider`; `ChatLLMProvider` base for Groq/OpenAI/Gemini/HuggingFace; deterministic `LocalLLMProvider` |
| `providers/nlp` | Sentiment/emotion with lazy transformer singletons and a labelled heuristic fallback |
| `workers` | Celery app and the optimisation task (shared with the in-process executor) |

## The optimisation loop

`OptimizationController.optimize` treats the user's text as the first **champion** and scores it like any variant.
Each round:

1. **Generate.** Round one makes one call per persuasive angle (pain point, outcome, proof, curiosity, moment); later rounds
   rewrite the `BEAM_WIDTH` best ideas using their own critic directives. Calls run in parallel; near-duplicates are dropped.
   Templates are never mixed into LLM output (a full fallback is labelled `local`).
2. **Check and shortlist.** Safety rules, simulation and heuristic scores are free; the top `JUDGE_TOP_K` go on. Those that pass
   the fact check are scored by the LLM judge.
3. **Fact check.** `FactChecker` compares each shortlisted text with the user's own text, brief and brand terms (never with a parent
   variant, so errors can't become sources). Free rules catch new numbers and dropped qualifiers; the judge model checks every
   other claim. Failing copy gets one correction by the writer, passes the usual gates again and is re-checked; if it still
   fails it is `rejected` and never judged. Without a model only numbers are checked, and the result says so.
4. **Challenge.** `PairwiseJudge` compares each shortlisted variant with the champion in both orders. Only a verdict that
   survives the swap counts; ties keep the champion. Without an LLM, the heuristic score gain must reach
   `convergence_threshold`.
5. **Critique** the next beam, unless this was the last round.

It stops at `target_score`, when a later round produces no new champion, or at `max_iterations`. The final champion then faces
the original directly, because preferences are not always transitive. The result carries `original`, `comparison`
(`improved` | `kept_original` | `no_original`) and `llm_usage`. Cancel and deadline are checked between steps.

With the defaults and four variants, a round costs about 4 writing, 2 fact-check, 2 scoring and 4 comparison calls, plus up to 4
to correct and re-check, and 2 critic calls between rounds. `LLMCall` records tokens, latency and cost for each one.

## Scoring

Seven dimensions, weighted into the *attention coefficient* (weights live in `SCORE_WEIGHTS`):

| Dimension | Default weight |
|---|---|
| clarity | 0.20 |
| engagement | 0.25 |
| emotional_resonance | 0.20 |
| readability | 0.15 |
| originality | 0.10 |
| brand_fit | 0.05 |
| safety | 0.05 |

Each dimension = `judge_blend_weight × LLM judge + (1 − w) × heuristic` (default 0.7 / 0.3). The heuristic layer
uses word-boundary matching, stemming, diminishing returns and a shared keyword-stuffing penalty. The judge makes
one temperature-0 JSON call per variant, validated by Pydantic (score 0–100, one-sentence rationale, evidence quote),
retries once on invalid JSON, caches by `hash(text + params + rubric_version)`, and falls back to heuristics (with a
circuit breaker after repeated transport failures). Every score reports its `engine` (`hybrid` | `heuristic`) and
per-dimension `details`; simulation results report `transformer` | `heuristic` | `llm`.

## Job execution

`POST /optimize` always returns `202 {job_id}`. `JOB_EXECUTION_MODE=auto` probes the Celery broker (≤0.5 s, cached);
locally it falls back to FastAPI `BackgroundTasks`, in production it returns `503` before creating a job.
Progress (`iteration`, `total_iterations`, `percent`, `stage`) is written throttled to the job document.
`POST /jobs/{id}/cancel` sets a flag checked between variants/iterations; `JOB_TIMEOUT_SECONDS` bounds each job.

## Data

MongoDB only. Indexes (`app/db/indexes.py`): unique `users.email`; jobs by `(user_id, created_at)`, status and
content type; a TTL index on `jobs.expires_at` (`JOB_RETENTION_DAYS`); a unique `(user_id, endpoint, key)` index with
TTL for idempotency keys.
