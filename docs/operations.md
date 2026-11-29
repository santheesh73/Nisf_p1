# Operations

## Health

- `GET /health/live` – process is up (also `/health`, `/api/v1/health`).
- `GET /health/ready` – reports **mongo**, **redis**, **celery** and **llm** separately. `503` when Mongo is down, or in
  production when Redis/the broker is unavailable. Celery reports `degraded` when the broker is up but no worker answers.

## Logging

JSON logs with `request_id` and `job_id` on every record (contextvars; the request id is passed into Celery tasks). Driver
heartbeat noise is silenced. Errors use one envelope: `{"error": {"code", "message", "request_id"}}`; stack traces are never
returned unless `DEBUG=true`.

## Limits and protection

- Rate limits per authenticated user (else client IP) using atomic Redis `MULTI/EXEC` windows with in-memory fallback;
  responses carry `X-RateLimit-*` and `Retry-After`. `X-Forwarded-For` is honoured only from `TRUSTED_PROXIES`.
- Request bodies are limited on the real stream (`MAX_REQUEST_BYTES`).
- `Idempotency-Key` on `/optimize` and `/generate` replays the first response (same key + different body → `409`).

## Jobs

Per-job timeout (`JOB_TIMEOUT_SECONDS`), cancel endpoint, progress throttling, TTL cleanup (`JOB_RETENTION_DAYS`).
Every progress/status write refreshes `heartbeat_at`. A running job silent for longer than `JOB_TIMEOUT_SECONDS +
STALE_JOB_GRACE_SECONDS`, or a queued job older than `QUEUED_JOB_TIMEOUT_SECONDS`, is marked failed when it is next read and
by a sweep at API startup, so a crashed worker never leaves clients polling forever.

## Startup

In production the API refuses to start if the unique indexes (users.email, idempotency keys) cannot be created.
`/health/ready` reports `missing_unique_indexes` if they are ever dropped.

## Rate limiting without Redis

`RATE_LIMIT_REQUIRE_REDIS` (default: on in production) returns `503` on limited endpoints while Redis is unreachable instead of
falling back to per-process counters.

## Monitoring suggestions

Uptime checks on `/health/ready`; alert on job failure rate, LLM fallback count (`llm_*_falling_back` logs), judge
unavailability (`judge_unavailable_using_heuristics`), 429 rate and Mongo/Redis latency. Do not log prompts or secrets.
