import re
import uuid

from fastapi import APIRouter, Depends, Response, status
from fastapi.responses import FileResponse

from app.core.types import Page, PageNumber, PageSize, SearchTerm, fold
from app.modules.auth.dependencies import CurrentAdmin, DbSession, require_admin
from app.modules.video import jobs, retention, service
from app.modules.video.models import VideoJob
from app.modules.video.schemas import (
    JobCreate,
    JobKind,
    JobOut,
    JobStatus,
    KeepUpdate,
    Retention,
    RetentionUpdate,
    TemplateOut,
    VideoCreate,
    VideoDetail,
    VideoListItem,
    VideoUpdate,
)
from app.modules.video.templates import TEMPLATES

router = APIRouter(tags=["video"], dependencies=[Depends(require_admin)])


def video_detail(db: DbSession, video_id: uuid.UUID) -> VideoDetail:
    state = service.get_state(db, video_id)
    return VideoDetail(
        **VideoListItem.model_validate(state.video).model_dump(),
        spec=state.spec,
        media=list(state.media.values()),
        issues=state.issues,
        problems=state.problems,
        target_seconds=(state.video.studio or {}).get("target_seconds"),
        versions=service.list_versions(db, state.video),
    )


def _job(job: VideoJob) -> JobOut:
    job.file_available = jobs.file_available(job)
    return JobOut.model_validate(job)


@router.get("/video-templates", response_model=list[TemplateOut])
def list_templates():
    return list(TEMPLATES.values())


@router.get("/videos", response_model=Page[VideoListItem])
def list_videos(
    db: DbSession,
    q: SearchTerm = None,
    product_id: uuid.UUID | None = None,
    deleted: bool = False,
    page: PageNumber = 1,
    page_size: PageSize = 20,
):
    items, total = service.list_videos(
        db, q=q, product_id=product_id, deleted=deleted, page=page, page_size=page_size
    )
    return {"items": items, "total": total, "page": page, "page_size": page_size}


@router.post("/videos", response_model=VideoDetail, status_code=status.HTTP_201_CREATED)
def create_video(payload: VideoCreate, db: DbSession, admin: CurrentAdmin):
    return video_detail(db, service.create_video(db, admin, payload))


@router.get("/videos/{video_id}", response_model=VideoDetail)
def get_video(video_id: uuid.UUID, db: DbSession):
    return video_detail(db, video_id)


@router.put("/videos/{video_id}", response_model=VideoDetail)
def update_video(video_id: uuid.UUID, payload: VideoUpdate, db: DbSession, admin: CurrentAdmin):
    service.update_video(db, admin, video_id, payload)
    return video_detail(db, video_id)


@router.delete("/videos/{video_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_video(video_id: uuid.UUID, db: DbSession, admin: CurrentAdmin) -> None:
    service.delete_video(db, admin, video_id)


@router.post("/videos/{video_id}/restore", response_model=VideoDetail)
def restore_video(video_id: uuid.UUID, db: DbSession, admin: CurrentAdmin):
    service.restore_video(db, admin, video_id)
    return video_detail(db, video_id)


@router.post("/videos/{video_id}/jobs", response_model=JobOut, status_code=status.HTTP_202_ACCEPTED)
def request_job(video_id: uuid.UUID, payload: JobCreate, db: DbSession):
    """Põe a prévia ou o MP4 na fila. O andamento fica em /video-jobs/{id}."""
    return _job(jobs.request_job(db, video_id, payload.kind))


@router.get("/video-jobs", response_model=Page[JobOut])
def list_jobs(
    db: DbSession,
    video_id: uuid.UUID | None = None,
    product_id: uuid.UUID | None = None,
    kind: JobKind | None = None,
    status: JobStatus | None = None,
    page: PageNumber = 1,
    page_size: PageSize = 20,
):
    items, total = jobs.list_jobs(
        db,
        video_id=video_id,
        product_id=product_id,
        kind=kind,
        status=status,
        page=page,
        page_size=page_size,
    )
    return {
        "items": [_job(item) for item in items],
        "total": total,
        "page": page,
        "page_size": page_size,
    }


@router.get("/video-jobs/{job_id}", response_model=JobOut)
def get_job(job_id: uuid.UUID, db: DbSession):
    return _job(jobs.get_job(db, job_id))


@router.post("/video-jobs/{job_id}/cancel", response_model=JobOut)
def cancel_job(job_id: uuid.UUID, db: DbSession):
    return _job(jobs.cancel_job(db, job_id))


@router.get("/video-retention", response_model=Retention)
def get_retention(db: DbSession):
    """A limpeza automática: se está ligada, o que ela vai apagar e quando."""
    return retention.panel(db)


@router.put("/video-retention", response_model=Retention)
def update_retention(payload: RetentionUpdate, db: DbSession, admin: CurrentAdmin):
    retention.update_setting(db, admin, payload.enabled, payload.confirmed)
    return retention.panel(db)


@router.put("/video-jobs/{job_id}/keep", response_model=Retention)
def keep_file(job_id: uuid.UUID, payload: KeepUpdate, db: DbSession):
    retention.set_keep(db, job_id, payload.keep)
    return retention.panel(db)


def _filename(job: VideoJob, extension: str) -> str:
    words = re.findall(r"[a-z0-9]+", fold(job.video.title))
    return f"{'-'.join(words)[:80] or 'video'}-v{job.revision}.{extension}"


@router.get("/video-jobs/{job_id}/file")
def job_file(job_id: uuid.UUID, db: DbSession, download: bool = False) -> FileResponse:
    job, path = jobs.available_path(db, job_id)
    return FileResponse(
        path,
        media_type="video/mp4",
        filename=_filename(job, "mp4"),
        content_disposition_type="attachment" if download else "inline",
        headers={"Content-Security-Policy": "default-src 'none'; sandbox"},
    )


@router.delete("/video-jobs/{job_id}/file", status_code=status.HTTP_204_NO_CONTENT)
def remove_job_file(job_id: uuid.UUID, db: DbSession) -> None:
    jobs.remove_file(db, job_id)


@router.get("/video-jobs/{job_id}/subtitles")
def job_subtitles(job_id: uuid.UUID, db: DbSession) -> Response:
    content = jobs.subtitles(db, job_id)
    filename = _filename(jobs.get_job(db, job_id), "srt")
    return Response(
        content,
        media_type="application/x-subrip; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
