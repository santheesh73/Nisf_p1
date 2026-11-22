"""Per-request / per-job context propagated into every log record."""

from contextvars import ContextVar

request_id_var: ContextVar[str | None] = ContextVar("request_id", default=None)
job_id_var: ContextVar[str | None] = ContextVar("job_id", default=None)


def get_request_id() -> str | None:
    return request_id_var.get()
