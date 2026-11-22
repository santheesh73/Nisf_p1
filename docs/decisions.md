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
