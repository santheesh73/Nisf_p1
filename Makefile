.PHONY: help install dev test lint format eval docker-up docker-down

PY ?= python3
VENV ?= backend/.venv
BIN := $(VENV)/bin

help: ## List targets
	@grep -E '^[a-z-]+:.*##' $(MAKEFILE_LIST) | awk -F':.*## ' '{printf "  %-12s %s\n", $$1, $$2}'

install: ## Create the backend venv and install backend + frontend dependencies
	$(PY) -m venv $(VENV)
	$(BIN)/pip install -r backend/requirements.txt -r backend/requirements-dev.txt
	cd frontend && npm ci

dev: ## Run API (reload), then use `make dev-worker` / `make dev-web` in other terminals
	cd backend && ../$(BIN)/uvicorn app.main:app --reload --port 8000 --no-proxy-headers

dev-worker: ## Run the Celery worker (optional locally: jobs fall back to in-process)
	cd backend && ../$(BIN)/celery -A app.workers.celery_app.celery_app worker --loglevel=INFO

dev-web: ## Run the Vite dev server
	cd frontend && npm run dev

test: ## Backend (pytest + coverage) and frontend (vitest) tests
	cd backend && ../$(BIN)/python -m pytest --cov=app/services --cov=app/core --cov-fail-under=80
	cd frontend && npm run test

lint: ## ruff + mypy + eslint + prettier check
	cd backend && ../$(BIN)/ruff check . && ../$(BIN)/ruff format --check . && ../$(BIN)/mypy app
	cd frontend && npm run lint && npm run format:check

format: ## Auto-format backend and frontend
	cd backend && ../$(BIN)/ruff check --fix . && ../$(BIN)/ruff format .
	cd frontend && npm run format

eval: ## Regenerate backend/eval/REPORT.md (offline rubric-proxy judge)
	cd backend && ../$(BIN)/python -m eval.run_eval

docker-up: ## Build and start the full stack (mongo, redis, backend, worker, frontend)
	docker compose up --build -d
	@echo "UI: http://localhost:5173   API: http://localhost:8000/health/ready"

docker-down: ## Stop the stack (data volumes are kept; add -v to wipe)
	docker compose down
