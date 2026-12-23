# NISF — Neuro-Iterative Synthesis Framework

**NISF is an iterative marketing-copy optimizer.** Paste a draft or a brief and NISF generates several variants, checks them for safety, simulates audience sentiment and emotion, scores each on seven dimensions with a hybrid LLM-judge + heuristic scorer, and only replaces the current best when a new variant beats it head to head. Your original copy is the first one to beat, so NISF never hands you a rewrite that lost to what you already had.

![Optimization result](docs/screenshots/result.png)

## How it works

```mermaid
flowchart LR
    O[Your original copy] --> S0[Score it like any variant] --> CH{{Champion}}
    O --> B[Write variants from distinct angles]
    B --> C[Safety check] --> D[Simulate reactions] --> E[Score and shortlist]
    E --> FC[Fact check: correct once or reject]
    FC --> F[Head to head against the champion, in both orders]
    F -->|clear win| CH
    CH --> G[Critic directives for the best 2 ideas]
    G -->|still improving| B
    CH -->|target reached, no new winner, or max rounds| X[Final head to head against your original]
    X --> H[New copy, or your original if nothing beat it]
```

Every score and simulation result states which **engine** produced it (`hybrid`/`heuristic` for scores, `transformer`/`heuristic` for simulation), and the critic is an LLM whenever a model is configured (rule-based directives are only the fallback).

## Features

- Async jobs: `POST /optimize` returns `202` + `job_id` immediately; real per-iteration progress, cancellation, per-job timeout, idempotency keys.
- Proof against your original: every challenger is compared in both orders (A/B and B/A) and must win both; ties keep the current copy. Use a separate judge model (`JUDGE_PROVIDER`/`JUDGE_MODEL`) so the writer isn't marking its own work.
- Fact check: every claim is compared with your text and brief. Copy that invents or changes facts (such as "from $49" becoming "just $49") is corrected once, then rejected. An AI check can miss things, so read copy before publishing.
- Tokens, latency and cost recorded for every LLM call and shown per job.
- Hybrid explainable scoring with per-dimension rationale and evidence quotes; keyword-stuffing resistant.
- Safety: word-boundary moderation with a marketing-idiom allowlist, optional LLM moderation, prompt-injection filtering, and delimited `<user_data>` blocks in every prompt.
- Providers: Groq, OpenAI, Gemini, Hugging Face, and a deterministic offline provider (no API keys needed).
- Security: bcrypt with a password policy, JWT in an httpOnly `SameSite=Lax` cookie with CSRF protection and server-side revocation on logout, per-user rate limiting, body-size limits, ownership checks, a single error envelope.
- Honest degraded modes: offline demo results are labelled, non-English copy is refused by the English-only offline generator, and orphaned jobs are failed instead of polling forever.
- React SPA: lazy-loaded pages, accessible forms, live progress, engine badges, global error boundary, 401 → login → back to the original page.

## Tech stack

FastAPI · MongoDB (pymongo/motor) · Redis · Celery · Pydantic v2 · bcrypt/PyJWT · React 18 · Vite · Tailwind · Zustand · Recharts · Vitest · Docker/nginx.

## Scoring

| Dimension | Weight |
|---|---|
| clarity | 0.20 |
| engagement | 0.25 |
| emotional_resonance | 0.20 |
| readability | 0.15 |
| originality | 0.10 |
| brand_fit | 0.05 |
| safety | 0.05 |

The weighted sum is the **attention coefficient**. Weights are configurable via `SCORE_WEIGHTS`.

**Hybrid scorer.** A fast heuristic layer (word-boundary matching, stemming, diminishing returns, a shared stuffing penalty) is always computed. When a real LLM is configured, a judge scores each variant once (temperature 0, strict JSON validated by Pydantic: score 0–100, one-sentence rationale, evidence quote, anchored rubric tailored to content type/tone/platform). Each dimension is `0.7 × judge + 0.3 × heuristic` by default (`JUDGE_BLEND_WEIGHT`). Invalid JSON is retried once, then the heuristic is used; results are cached in Redis by `hash(text + params + rubric_version)`. See [docs/architecture.md](docs/architecture.md).

## Screenshots

![Result page](docs/screenshots/result.png)
*Result page: best variant, per-dimension engine badges, judge rationale, simulation, critic directives.*

Placeholders for more captures (add PNGs to `docs/screenshots/`): `optimize.png` (optimize form), `progress.png` (live per-iteration progress), `history.png` (job history).

## Quick start

### Docker (everything: mongo, redis, API, worker, UI)

```bash
docker compose up --build
```

Open http://localhost:5173, register, and run an optimization. No API keys are needed (deterministic local provider). Optionally `cp .env.example .env` to add keys.

### Manual

```bash
# backend
cd backend
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt -r requirements-dev.txt   # add -r requirements-ml.txt for transformers
cp .env.example .env
uvicorn app.main:app --reload --port 8000 --no-proxy-headers
```

```bash
# worker (optional locally: jobs fall back to in-process execution)
cd backend && celery -A app.workers.celery_app.celery_app worker --loglevel=INFO
```

```bash
# frontend
cd frontend && npm ci && npm run dev
```

MongoDB and Redis must be running (`docker compose up mongodb redis`). `make help` lists shortcuts (`install`, `dev`, `test`, `lint`, `format`, `eval`, `docker-up`, `docker-down`).

## Environment variables

Full, commented lists: [`backend/.env.example`](backend/.env.example), [`.env.example`](.env.example), [`frontend/.env.example`](frontend/.env.example).

| Variable | Default | Purpose |
|---|---|---|
| `APP_ENV` | `local` | `local` \| `test` \| `production` |
| `JWT_SECRET_KEY` | random (local) | Required, ≥32 chars, in production |
| `MONGODB_URL` / `REDIS_URL` | localhost | Datastores |
| `CELERY_BROKER_URL` | redis db 1 | Job queue |
| `JOB_EXECUTION_MODE` | `auto` | `auto` \| `celery` \| `inprocess` |
| `JOB_TIMEOUT_SECONDS` | `300` | Per-job limit |
| `LLM_PROVIDER` | `local` | `local` \| `groq` \| `openai` \| `gemini` \| `huggingface` |
| `GROQ_API_KEY` etc. | – | Provider keys |
| `LLM_CALL_TIMEOUT_SECONDS` | `20` | Per-LLM-call timeout |
| `ENABLE_LLM_JUDGE` / `JUDGE_BLEND_WEIGHT` | `true` / `0.7` | LLM-as-judge scoring |
| `SCORE_WEIGHTS` | see above | JSON, must sum to 1 |
| `ENABLE_TRANSFORMERS` | auto | Transformer sentiment/emotion when installed |
| `ENABLE_LLM_MODERATION` | `false` | Extra LLM moderation pass |
| `ALLOWED_ORIGINS` | localhost:5173… | Explicit CORS origins |
| `TRUSTED_PROXIES` | empty | Proxies allowed to set `X-Forwarded-For` |
| `RATE_LIMIT_ENABLED`, `AUTH_RATE_LIMIT_ATTEMPTS` | `true`, `10` | Rate limiting |
| `RATE_LIMIT_REQUIRE_REDIS` | on in production | 503 instead of per-process limits when Redis is down |
| `JUDGE_PROVIDER`, `JUDGE_MODEL` | writer's | Separate model for scoring and head-to-heads |
| `LLM_PRICES` | empty | JSON prices per 1M tokens; without them cost is shown as unknown |
| `BEAM_WIDTH`, `LLM_MAX_PARALLEL_CALLS` | `2`, `6` | Ideas kept per round; parallel LLM calls per job |
| `ENABLE_FACT_CHECK` | `true` | Correct or reject copy with claims you never made |
| `LLM_REQUESTS_PER_MINUTE` | `0` | Pace calls to your provider's limit (0 = off) |
| `JUDGE_TOP_K` | `2` | Variants per iteration sent to the LLM judge (0 = all) |
| `STALE_JOB_GRACE_SECONDS`, `QUEUED_JOB_TIMEOUT_SECONDS` | `120`, `1800` | When orphaned jobs are marked failed |
| `PASSWORD_BREACH_CHECK` | `false` | Breached-password check on register (k-anonymity) |
| `MAX_REQUEST_BYTES` | `20000` | Request body limit |
| `JOB_RETENTION_DAYS` | `90` | Mongo TTL for jobs |
| `VITE_API_BASE_URL` | empty | Same-origin API (keep empty) |

## API

All under `/api/v1`; errors are `{"error": {"code", "message", "request_id"}}`.

| Method & path | Description |
|---|---|
| `POST /auth/register`, `POST /auth/login`, `POST /auth/logout` | Session (cookie) + bearer token |
| `GET /auth/me`, `GET /auth/config` | Current user (+CSRF token), auth mode |
| `POST /optimize` | Start a job → `202 {job_id}` (`Idempotency-Key` supported) |
| `GET /jobs/{id}/status` | Status + `iteration`, `total_iterations`, `percent`, `stage` |
| `GET /jobs/{id}/result` | Variants, scores (with engines/rationales), directives, history |
| `POST /jobs/{id}/cancel` | Cancel a queued/running job |
| `POST /score` | Score one text |
| `POST /generate/text` | Generate variants (`Idempotency-Key` supported) |
| `GET /history`, `POST /feedback`, `GET /templates` | History, performance feedback, templates |
| `GET /health/live`, `GET /health/ready` (also `/health`) | Liveness; readiness per dependency |

## Testing

```bash
cd backend
pytest --cov=app/services --cov=app/core --cov-fail-under=80   # unit + integration + e2e (mongomock/fakeredis)
NISF_TEST_MONGO_URL=mongodb://localhost:27017 pytest -m mongo   # real-MongoDB suite
ruff check . && ruff format --check . && mypy app
python -m eval.run_eval                                         # regenerate eval/REPORT.md
cd ../frontend && npm run lint && npm run test && npm run build
```

## Evaluation

`backend/eval/` holds 39 hand-rated copy samples, a Spearman-correlation report and a keyword-stuffing attack. Latest offline run (details and caveats in [`backend/eval/REPORT.md`](backend/eval/REPORT.md)):

| Scorer | Spearman ρ vs. ratings | Mean change under stuffing attack |
|---|---|---|
| legacy heuristics (pre-hardening) | −0.21 | +7.2 (rewarded stuffing) |
| hardened heuristics | 0.86 | −57.0 |
| hybrid (judge + heuristics) | 0.82 | −66.6 |

> Offline, the hybrid does **not** beat the heuristics alone; whether a real LLM judge does is unmeasured. The offline judge is a deterministic rubric proxy, **not an LLM**, and the ratings are the author's subjective labels. Run `python -m eval.run_eval --judge configured` with an API key to measure a real model.

### Fact check

`python -m eval.fact_eval` runs the checker on 20 hand-labelled texts. With `qwen/qwen3.8-27b` on 23 December 2026 it caught 9 of 9 false texts it answered (one call got no answer) and cleared 9 of 10 faithful ones. That is a small sanity check, not a benchmark.

### Blind human test (the one that matters)

Scores are predictions. This checks whether people actually prefer NISF's copy to 50 ordinary drafts and to a single plain LLM prompt:

```bash
cd backend
python -m eval.blind_test build --out blind                      # needs a real LLM key; safe to re-run, it resumes
python -m eval.blind_test score --out blind rater1.csv rater2.csv   # filled-in copies of blind/sheet.csv
```

It passes when raters choose NISF over the draft in at least 65% of 100+ comparisons and over the plain prompt more often than not. **It has not been run yet.**

## Project structure

```
.
├── backend/
│   ├── app/{api,core,db,pipelines,prompts,providers,repositories,schemas,services,utils,workers,tests}
│   ├── eval/                 # dataset, proxy judge, Spearman report
│   ├── requirements{,-dev,-ml}.txt
│   └── Dockerfile
├── frontend/                 # React + Vite SPA (Vitest, ESLint, Prettier, nginx image)
├── docs/{architecture,auth,operations,decisions}.md, screenshots/
├── docker-compose.yml        # mongo, redis, backend, worker, frontend
├── DEPLOYMENT.md             # provider-agnostic readiness notes
└── Makefile
```

## Roadmap

- Streaming progress (SSE) instead of polling; refresh tokens.
- Real-LLM eval runs tracked over time; larger rated dataset.
- Image/audio/video pipelines (interfaces already stubbed).
- Per-workspace brand voice profiles and A/B result import.


---

<div align="center">

<a href="https://github.com/santheesh73">
  <img src="https://img.shields.io/badge/Author-Santheesh%20S-181717?style=for-the-badge&logo=github&logoColor=white" alt="Author" />
</a>
<a href="https://github.com/santheesh73?tab=repositories">
  <img src="https://img.shields.io/badge/Portfolio-Projects-DC2626?style=for-the-badge&logo=git&logoColor=white" alt="Projects" />
</a>

<br>

<sub>Developed for the Educational purpose</sub><br>
<sub>Crafted with care by <a href="https://github.com/santheesh73"><b>Santheesh S</b></a></sub>

</div>

