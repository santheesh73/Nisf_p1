# Decision log

Short ADR-style records for choices made while hardening NISF.

1. **bcrypt directly, PyJWT instead of passlib/python-jose.** passlib 1.7.4 breaks with bcrypt ≥ 4.1 backend detection;
   python-jose is poorly maintained. Both replacements are hard dependencies that fail loudly at import.
2. **Reject (not truncate) passwords over 72 bytes.** Silent truncation weakens passwords; the limit is enforced in the schema (422).
3. **Cookie session + double-submit CSRF; bearer still accepted.** The SPA never touches the JWT. Bearer requests skip CSRF
   (not ambient credentials). The login body still returns `access_token` for API/CLI clients.
4. **Same-site deployment.** `SameSite=Lax` cookies need the SPA and API on one site, so nginx/Vite proxy `/api`
   and `VITE_API_BASE_URL` defaults to empty.
5. **Score `engine` values are `hybrid | heuristic`; simulation uses `transformer | heuristic | llm`.** "hybrid" is more honest
   than "llm" for a blend. `llm` is reserved for simulation backends and is not used yet.
6. **Offline eval uses a rubric-proxy judge.** No API key/network is assumed, so `eval/proxy_judge.py` stands in for an LLM
   through the production JSON protocol. The report states this prominently; `--judge configured` evaluates a real model.
7. **Keyword-stuffing is a shared penalty, not just an engagement tweak.** Single-metric fixes were still gamed via readability, so
   `scoring/stuffing.py` subtracts one penalty from every dimension except safety.
8. **Jobs run in-process locally, Celery in production.** `auto` probes the broker (≤0.5 s, cached) and falls back to `BackgroundTasks`
   locally; production returns 503 before creating a job. Compose forces `celery`.
9. **Failed jobs don't re-raise to Celery.** The task records the failure and returns; the previous autoretry would re-run an already failed job.
10. **mongomock for most tests, real Mongo for `@pytest.mark.mongo`.** Mongo tests skip unless `NISF_TEST_MONGO_URL` is set; CI sets it.
11. **Torch is optional.** `requirements-ml.txt`/`WITH_ML=true`; transformers are used automatically when installed, otherwise labelled heuristics.
12. **Idempotency reserves the key first.** Concurrent duplicates get `409` instead of creating two jobs.
13. **Direct dependencies only in `requirements.txt`** (exact pins); transitive packages are resolved by pip.
14. **Production refuses to start without its unique indexes.** Duplicate emails and duplicate idempotent jobs depend on them;
    `/health/ready` also reports missing ones. Local mode only logs.
15. **Stale jobs are detected lazily, not by a scheduler.** Status/result reads and a startup sweep fail jobs with no heartbeat for
    `JOB_TIMEOUT_SECONDS + STALE_JOB_GRACE_SECONDS` (or queued longer than `QUEUED_JOB_TIMEOUT_SECONDS`). No extra process needed.
16. **The offline provider refuses non-English copy (422 `unsupported_language`)** instead of producing mixed-language templates;
    heuristic scores of non-English copy carry a warning. Tokenisers are Unicode-aware.
17. **Offline demo mode is labelled** on job results and generation responses (`notices`), so template output is never mistaken
    for LLM optimisation.
18. **Per-token revocation via a `jti` denylist in MongoDB** (TTL = token expiry). Durable across restarts; one indexed lookup
    per authenticated request. Tokens issued before this change (no `jti`) are rejected once.
19. **Password policy = length + blocklist + no name/email + optional HIBP k-anonymity check** (NIST 800-63B), no composition rules.
20. **Registration still answers 409 for an existing email**, with a non-committal message and equalised timing. Fully hiding account
    existence needs an email-verification flow (out of scope: no mail infrastructure).
21. **Rate limits fail closed in production when Redis is down** (503 + Retry-After) rather than silently multiplying limits per replica.
22. **Only the top-K variants per iteration are judged** (`JUDGE_TOP_K=2`), and selection happens among judged variants, since hybrid and
    heuristic-only numbers are not comparable. Bounds judge calls to roughly `iterations x (K + 1)`.
23. **The original is the first champion, and ties keep the incumbent.** NISF may return the user's own copy; that is a valid
    answer, reported as `kept_original`.
24. **Champions are chosen head to head, in both orders.** Models compare more steadily than they score, but favour a position.
    A verdict that flips when the order is swapped is a tie. Costs two calls per comparison, run in parallel and cached.
25. **The judge can be another model** (`JUDGE_PROVIDER`/`JUDGE_MODEL`). The default is the writer, because most setups have one
    key; results say whether the judge was independent.
26. **Unknown cost is shown as unknown.** Prices come only from `LLM_PRICES`; none are built in because they go stale.
27. **Bad copy is not unsafe copy.** Quality penalties no longer lower the safety dimension: a missing call-to-action phrase could
    push good LLM copy under the safety gate and discard it.
28. **Retired default models replaced:** Groq `openai/gpt-oss-120b`, Gemini `gemini-3.8-flash`. Both think before answering, so the
    providers add token headroom. OpenAI's `gpt-4o-mini` is due to shut down on 14 January 2027 and still needs a successor.
29. **CI builds and exercises the real compose stack** (`scripts/smoke_stack.py`), without deploying anything.
30. **Facts are a gate, not a score.** The first real runs turned "plans start at $49" into "for just $49", and the judge preferred
    it. Persuasive false copy must not be able to win on points, so it is corrected or rejected before judging.
31. **If no copy passes, NISF returns the original**, or nothing for brief-only jobs, rather than its least-bad false version.
32. **Calls are paced per process** (`LLM_REQUESTS_PER_MINUTE`). A limiter shared between workers belongs with scaling.
33. **One place decides the client IP.** uvicorn's own `X-Forwarded-For` handling is off and the bundled nginx overwrites the header;
    otherwise a caller could pick a new IP per request and dodge the login limit.
34. **No product-specific scoring rules.** Rules tuned for one smartphone ad took 90 points off every other persuasive Instagram ad and
    discarded it. Format-specific penalties and canned lines now apply only to the offline template writer.
35. **A model's work is never topped up or reworded with templates.** `/generate/text` may return fewer variants than asked, and each one is
    fact-checked; a rejected variant can't be sent to Optimize, where its claims would count as the user's own.
36. **Feedback is validated before it is stored.** Rates are fractions calculated from the counts, clicks can't exceed impressions and the
    variant must belong to the job. Bad data here would later teach the scorer the wrong lesson.
37. **The eval no longer claims that the hybrid beats the heuristics.** With rule 34 fixed, the heuristics lead the stand-in judge (0.86 vs 0.82).
    Only a run with a real judge (`--judge configured`) can answer that question.
