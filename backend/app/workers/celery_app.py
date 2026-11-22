from celery import Celery

from app.core.config import get_settings

settings = get_settings()
celery_app = Celery(
    "nisf",
    broker=settings.celery_broker_url,
    backend=settings.celery_result_backend,
    include=["app.workers.optimization_tasks", "app.workers.scoring_tasks", "app.workers.feedback_tasks"],
)
celery_app.conf.update(
    task_track_started=True,
    task_serializer="json",
    result_serializer="json",
    accept_content=["json"],
    timezone="UTC",
    enable_utc=True,
    broker_connection_timeout=0.5,
    broker_transport_options={"socket_connect_timeout": 0.3, "socket_timeout": 2},
    broker_connection_retry_on_startup=True,
    task_soft_time_limit=settings.job_timeout_seconds + 30,
    task_time_limit=settings.job_timeout_seconds + 60,
    worker_prefetch_multiplier=1,
)
