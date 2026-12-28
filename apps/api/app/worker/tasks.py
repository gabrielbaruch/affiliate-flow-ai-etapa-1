import uuid

from app.core import models  # noqa: F401  (registra todos os modelos)
from app.core.config import get_settings
from app.core.database import get_sessionmaker
from app.modules.auth.service import purge_expired_sessions
from app.modules.uploads import service as uploads
from app.modules.video import jobs, retention
from app.worker.celery_app import celery_app


@celery_app.task(name="maintenance.purge_expired_sessions")
def purge_expired_sessions_task() -> int:
    with get_sessionmaker()() as db:
        return purge_expired_sessions(db, get_settings())


# Os limites ficam acima do prazo do próprio renderizador, que registra a falha com clareza,
# e abaixo de 1 hora, quando o Redis devolveria a mensagem à fila.
@celery_app.task(name=jobs.RENDER_TASK, soft_time_limit=28 * 60, time_limit=30 * 60)
def render_video_task(job_id: str) -> None:
    with get_sessionmaker()() as db:
        jobs.run_job(db, uuid.UUID(job_id))


@celery_app.task(name="video.recover_jobs")
def recover_video_jobs_task() -> int:
    with get_sessionmaker()() as db:
        return jobs.recover_jobs(db)


@celery_app.task(name=uploads.PROCESS_TASK, soft_time_limit=28 * 60, time_limit=30 * 60)
def process_upload_task(upload_id: str) -> None:
    with get_sessionmaker()() as db:
        uploads.process(db, uuid.UUID(upload_id))


@celery_app.task(name="uploads.recover")
def recover_uploads_task() -> int:
    with get_sessionmaker()() as db:
        return uploads.recover(db)


@celery_app.task(name="video.clean_published")
def clean_published_videos_task() -> int:
    with get_sessionmaker()() as db:
        return retention.clean(db)
