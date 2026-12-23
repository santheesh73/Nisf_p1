# NISF Backend

FastAPI + MongoDB + Redis/Celery service. See the [root README](../README.md) for setup, the API table and environment
variables, and [docs/](../docs) for architecture, auth and operations.

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt -r requirements-dev.txt   # + requirements-ml.txt for transformers
cp .env.example .env
uvicorn app.main:app --reload --no-proxy-headers
pytest --cov=app/services --cov=app/core --cov-fail-under=80
python -m eval.run_eval          # scoring evaluation -> eval/REPORT.md
```
