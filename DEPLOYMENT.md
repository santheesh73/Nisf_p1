# Deployment readiness notes

Provider-agnostic. NISF ships container images and a local `docker-compose.yml`; choosing a host and deploying is up to you.

## Components

MongoDB 7 · Redis 7 · API (`backend/Dockerfile`, port 8000, `HEALTHCHECK /health/live`) · Celery worker (same image,
`celery -A app.workers.celery_app.celery_app worker`) · SPA behind nginx (`frontend/Dockerfile`, proxies `/api` to `BACKEND_URL`).

## Production checklist

- `APP_ENV=production`, `DEBUG=false`, `AUTH_ENABLED=true`, a random `JWT_SECRET_KEY` (≥ 32 chars; `openssl rand -hex 32`).
- Serve the SPA and API from the **same site** over HTTPS (cookies are `Secure` + `SameSite=Lax`); set `ALLOWED_ORIGINS` to explicit origins.
- Keep uvicorn's `--no-proxy-headers` (set in the image). Behind a load balancer, also set the SPA container's `CLIENT_IP_HEADER='$proxy_add_x_forwarded_for'`.
- Set `TRUSTED_PROXIES` to your load balancer/ingress ranges so rate limiting sees real client IPs.
- Run at least one worker; `JOB_EXECUTION_MODE=celery` (the API returns 503 if the broker is down).
- Choose an LLM provider key (`LLM_PROVIDER` + key) to enable the LLM judge and critic; otherwise heuristics are used and labelled.
- Optional: build with `--build-arg WITH_ML=true` for transformer sentiment/emotion.
- Probe `/health/ready` (readiness) and `/health/live` (liveness).
- Back up MongoDB (`mongodump` or managed backups); jobs expire via TTL after `JOB_RETENTION_DAYS`.
- Rotate secrets by redeploying with new values; never put secrets in `VITE_*` variables.

## Smoke test

`python scripts/smoke_stack.py https://your-host` runs these steps:
`/health/ready` → register → `POST /api/v1/optimize` (expect `202`) → poll `/jobs/{id}/status` → `/jobs/{id}/result`.
