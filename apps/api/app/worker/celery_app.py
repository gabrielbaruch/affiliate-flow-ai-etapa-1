from celery import Celery

from app.core.config import REDIS_DB_BROKER, REDIS_DB_RESULTS, get_settings

settings = get_settings()

celery_app = Celery(
    "affiliate_flow",
    broker=settings.redis_url(REDIS_DB_BROKER),
    backend=settings.redis_url(REDIS_DB_RESULTS),
    include=["app.worker.tasks"],
)
celery_app.conf.update(
    task_serializer="json",
    result_serializer="json",
    accept_content=["json"],
    timezone="UTC",
    enable_utc=True,
    result_expires=3600,
    task_acks_late=True,
    worker_prefetch_multiplier=1,
    task_soft_time_limit=270,
    task_time_limit=300,
    broker_connection_retry_on_startup=True,
    broker_transport_options={"socket_connect_timeout": 2, "socket_timeout": 5},
    beat_schedule={
        "purge-expired-sessions": {
            "task": "maintenance.purge_expired_sessions",
            "schedule": 3600.0,
        },
        "recover-uploads": {"task": "uploads.recover", "schedule": 60.0},
        "clean-published-videos": {"task": "video.clean_published", "schedule": 3600.0},
        "recover-video-jobs": {"task": "video.recover_jobs", "schedule": 60.0},
    },
)
