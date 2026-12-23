# syntax=docker/dockerfile:1
# Backend image: multi-stage, slim, non-root. Torch/transformers are opt-in:
#   docker build --build-arg WITH_ML=true -t nisf-backend:ml ./backend
ARG PYTHON_VERSION=3.12

# ---- builder: resolve and install dependencies into an isolated venv ------------------------
FROM python:${PYTHON_VERSION}-slim AS builder
ARG WITH_ML=false
ENV PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1
RUN python -m venv /opt/venv
ENV PATH="/opt/venv/bin:${PATH}"
WORKDIR /build
COPY requirements.txt requirements-ml.txt ./
RUN pip install -r requirements.txt \
 && if [ "${WITH_ML}" = "true" ]; then pip install -r requirements-ml.txt; fi

# ---- runtime: only the venv and the application code ----------------------------------------
FROM python:${PYTHON_VERSION}-slim AS runtime
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PATH="/opt/venv/bin:${PATH}"
RUN groupadd --system --gid 10001 app \
 && useradd --system --uid 10001 --gid app --home-dir /app --shell /usr/sbin/nologin app
COPY --from=builder /opt/venv /opt/venv
WORKDIR /app
COPY --chown=app:app app ./app
USER app
EXPOSE 8000
HEALTHCHECK --interval=15s --timeout=4s --start-period=25s --retries=5 \
  CMD python -c "import sys,urllib.request; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/health/live', timeout=3).status == 200 else 1)"
# --no-proxy-headers: only NISF's TRUSTED_PROXIES decides whether X-Forwarded-For is believed.
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--no-proxy-headers"]
