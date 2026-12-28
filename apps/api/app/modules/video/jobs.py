"""Tarefas de renderização: pedido, execução no worker, cancelamento e recuperação."""

import errno
import logging
import os
import shutil
import tempfile
import time
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session, selectinload

from app.core.config import get_settings
from app.core.database import flush_or_conflict
from app.core.errors import ConflictError, NotFoundError
from app.modules.media.models import MediaAsset
from app.modules.video.models import Video, VideoJob
from app.modules.video.overlays import CaptionPart, split_caption, spoken_caption
from app.modules.video.renderer import (
    FPS,
    PROFILES,
    RenderError,
    RenderInput,
    RenderResult,
    SceneInput,
    Source,
    render,
)
from app.modules.video.schemas import JobKind, JobStatus, VideoSpec
from app.modules.video.service import VideoState, get_state, load_media, lock_video, media_problems
from app.modules.video.speech import LEAD, needed_seconds, speeches, write_track
from app.modules.video.templates import TEMPLATES
from app.modules.voice.base import Speech, VoiceError
from app.worker.celery_app import celery_app

logger = logging.getLogger(__name__)

RENDER_TASK = "video.render"
ACTIVE = (JobStatus.QUEUED, JobStatus.RUNNING)
HEARTBEAT_SECONDS = 1
LOST_AFTER = timedelta(minutes=3)
REQUEUE_AFTER = timedelta(minutes=10)
LEFTOVER_AFTER_SECONDS = 2 * 3600
WORK_PREFIX = "affiliate-render-"


class _NoLongerRunning(Exception):
    """O registro deixou de estar em execução: cancelado ou dado como perdido."""


def job_path(job_id: uuid.UUID) -> Path:
    return get_settings().video_dir / f"{job_id}.mp4"


def original_path(upload_id: uuid.UUID) -> Path:
    """O arquivo como foi enviado. O vídeo e a tarefa usam o identificador do envio."""
    return get_settings().video_dir / f"{upload_id}.envio"


def file_available(job: VideoJob) -> bool:
    return (
        job.status == JobStatus.SUCCEEDED
        and job.file_removed_at is None
        and job_path(job.id).is_file()
    )


# --- pedido e consulta ---


def _used_media(state: VideoState) -> list[dict]:
    return [
        {
            "id": str(item.id),
            "title": item.title,
            "license": item.license,
            "attribution": item.attribution,
        }
        for item in state.media.values()
    ]


def _dispatch(job_id: uuid.UUID) -> None:
    celery_app.send_task(RENDER_TASK, args=[str(job_id)], retry=False)


def request_job(db: Session, video_id: uuid.UUID, kind: JobKind) -> VideoJob:
    lock_video(db, video_id)
    state = get_state(db, video_id)
    if state.problems:
        raise ConflictError(" ".join(state.problems))
    job = VideoJob(
        id=uuid.uuid4(),
        video_id=video_id,
        kind=kind,
        status=JobStatus.QUEUED,
        progress=0,
        revision=state.video.revision,
        spec=state.video.spec,
        media=_used_media(state),
    )
    db.add(job)
    flush_or_conflict(
        db, {"uq_video_jobs_active": "Já existe uma tarefa deste tipo em andamento para o vídeo."}
    )
    db.commit()
    try:
        _dispatch(job.id)
    except Exception as exc:
        logger.error("fila_indisponivel tarefa=%s tipo=%s", job.id, type(exc).__name__)
        _fail(db, job.id, "A fila de tarefas está fora do ar. Tente de novo em instantes.")
    return get_job(db, job.id)


def list_jobs(
    db: Session,
    *,
    video_id: uuid.UUID | None,
    product_id: uuid.UUID | None = None,
    kind: JobKind | None = None,
    status: JobStatus | None,
    page: int,
    page_size: int,
) -> tuple[list[VideoJob], int]:
    query = select(VideoJob)
    if video_id:
        query = query.where(VideoJob.video_id == video_id)
    if product_id:
        query = query.where(
            VideoJob.video_id.in_(
                select(Video.id).where(Video.product_id == product_id, Video.deleted_at.is_(None))
            )
        )
    if kind:
        query = query.where(VideoJob.kind == kind)
    if status:
        query = query.where(VideoJob.status == status)
    total = db.scalar(select(func.count()).select_from(query.subquery()))
    rows = db.scalars(
        query.options(selectinload(VideoJob.video))
        .order_by(VideoJob.created_at.desc(), VideoJob.id)
        .limit(page_size)
        .offset((page - 1) * page_size)
    )
    return list(rows), total


def get_job(db: Session, job_id: uuid.UUID) -> VideoJob:
    job = db.scalar(
        select(VideoJob)
        .where(VideoJob.id == job_id)
        .options(selectinload(VideoJob.video))
        .execution_options(populate_existing=True)
    )
    if job is None:
        raise NotFoundError("Tarefa não encontrada.")
    return job


def _finish(db: Session, job_id: uuid.UUID, only: tuple[JobStatus, ...], **values) -> bool:
    """Encerra a tarefa só se ela ainda estiver em um dos estados esperados."""
    now = datetime.now(UTC)
    changed = db.execute(
        update(VideoJob)
        .where(VideoJob.id == job_id, VideoJob.status.in_(only))
        .values(finished_at=now, heartbeat_at=now, **values)
    )
    db.commit()
    return changed.rowcount == 1


def _fail(db: Session, job_id: uuid.UUID, message: str, detail: str = "") -> bool:
    return _finish(
        db,
        job_id,
        ACTIVE,
        status=JobStatus.FAILED,
        error_message=message[:500],
        error_detail=detail or None,
    )


def cancel_job(db: Session, job_id: uuid.UUID) -> VideoJob:
    """O worker percebe no próximo sinal de vida, em cerca de um segundo, e para o FFmpeg."""
    get_job(db, job_id)
    if not _finish(db, job_id, ACTIVE, status=JobStatus.CANCELED):
        raise ConflictError("Esta tarefa já terminou.")
    return get_job(db, job_id)


def remove_file(db: Session, job_id: uuid.UUID) -> None:
    """Libera espaço em disco. O registro da tarefa continua."""
    if not file_available(get_job(db, job_id)):
        raise NotFoundError("Arquivo não encontrado.")
    db.execute(
        update(VideoJob)
        .where(VideoJob.id == job_id)
        .values(file_removed_at=datetime.now(UTC), removal_reason="user")
    )
    db.commit()
    unlink_files(job_id)


def unlink_files(job_id: uuid.UUID) -> None:
    job_path(job_id).unlink(missing_ok=True)
    original_path(job_id).unlink(missing_ok=True)


def available_path(db: Session, job_id: uuid.UUID) -> tuple[VideoJob, Path]:
    job = get_job(db, job_id)
    if not file_available(job):
        raise NotFoundError("Arquivo não encontrado. Gere o vídeo de novo.")
    return job, job_path(job_id)


def subtitles(db: Session, job_id: uuid.UUID) -> str:
    """Legendas em SRT, com os mesmos cortes e tempos do vídeo."""
    job = get_job(db, job_id)
    if job.video.origin == "upload":
        return ""
    spec = VideoSpec.model_validate(job.spec)

    def stamp(seconds: float) -> str:
        minutes, milliseconds = divmod(round(seconds * 1000), 60_000)
        whole, fraction = divmod(milliseconds, 1000)
        return f"00:{minutes:02}:{whole:02},{fraction:03}"

    timed = job.captions
    if timed is None:
        timed, start = [], 0.0
        short = spec.caption_style == "words"
        for scene in spec.scenes:
            length = _frames(scene.seconds) / FPS
            parts = split_caption(TEMPLATES[spec.template], scene.caption, length, short=short)
            timed += [(part.text, start + part.start, start + part.end) for part in parts]
            start += length
    return "\n".join(
        f"{number}\n{stamp(start)} --> {stamp(end)}\n{text}\n"
        for number, (text, start, end) in enumerate(timed, 1)
    )


# --- execução no worker ---


def _frames(seconds: float) -> int:
    return round(seconds * FPS)


def _timed_captions(spec: VideoSpec, text: str, speech: Speech) -> list[CaptionPart]:
    words = [(LEAD + word.start, LEAD + word.end) for word in speech.words]
    template = TEMPLATES[spec.template]
    return spoken_caption(template, text, words, short=spec.caption_style == "words")


def _render_input(
    db: Session, spec: VideoSpec, media: dict[uuid.UUID, MediaAsset], folder: Path
) -> tuple[RenderInput, list | None]:
    """O que o renderizador precisa e, com a voz do sistema, o tempo de cada legenda."""
    sources: dict[uuid.UUID, Source] = {}

    def source(media_id: uuid.UUID | None) -> Source | None:
        if media_id is None:
            return None
        if media_id not in sources:
            item = media[media_id]
            path = folder / f"midia{len(sources)}"
            path.write_bytes(db.scalar(select(MediaAsset.content).where(MediaAsset.id == media_id)))
            sources[media_id] = Source(path, item.kind, item.content_type)
        return sources[media_id]

    spoken = speeches(spec)
    frames, captions, timed, starts, elapsed = [], [], [], [], 0
    for scene, speech in zip(spec.scenes, spoken, strict=True):
        # Se a fala guardada se perdeu, a nova pode sair um pouco mais longa que a medida.
        seconds = max(scene.seconds, needed_seconds(speech)) if speech else scene.seconds
        parts = _timed_captions(spec, scene.spoken, speech) if speech else []
        start = elapsed / FPS
        timed += [
            (part.text, round(start + part.start, 3), round(start + part.end, 3)) for part in parts
        ]
        # Sem legenda própria, o texto já está escrito na tela.
        captions.append(tuple(parts) if scene.caption else ())
        frames.append(_frames(seconds))
        starts.append(start)
        elapsed += frames[-1]
    narration = source(spec.narration_id)
    if any(spoken):
        track = folder / "voz.wav"
        write_track(track, spoken, starts)
        narration = Source(track, "audio", "audio/wav")

    data = RenderInput(
        template=TEMPLATES[spec.template],
        disclosure=spec.disclosure,
        scenes=[
            SceneInput(
                frames=frames[index],
                source=source(scene.media_id),
                text=scene.text,
                caption=scene.caption,
                cover=scene.fit == "cover",
                motion=scene.motion,
                clip_start=scene.clip_start,
                clip_volume=scene.clip_volume / 100,
                move=scene.move,
                transition=scene.transition,
                captions=captions[index],
            )
            for index, scene in enumerate(spec.scenes)
        ],
        narration=narration,
        narration_is_voice=any(spoken),
        narration_volume=spec.narration_volume / 100,
        soundtrack=source(spec.soundtrack_id),
        soundtrack_volume=spec.soundtrack_volume / 100,
        caption_words=spec.caption_style == "words",
        dynamic=spec.pace == "dynamic",
        effects=spec.effects,
        simulation=spec.simulation,
    )
    return data, timed if any(spoken) else None


def run_job(db: Session, job_id: uuid.UUID) -> None:
    now = datetime.now(UTC)
    claimed = db.execute(
        update(VideoJob)
        .where(VideoJob.id == job_id, VideoJob.status == JobStatus.QUEUED)
        .values(status=JobStatus.RUNNING, started_at=now, heartbeat_at=now)
    )
    db.commit()
    if claimed.rowcount == 0:
        # Cancelada antes de começar, ou mensagem repetida da fila.
        return
    last_beat = 0.0

    def on_progress(percent: int) -> None:
        nonlocal last_beat
        if time.monotonic() - last_beat < HEARTBEAT_SECONDS:
            return
        last_beat = time.monotonic()
        alive = db.execute(
            update(VideoJob)
            .where(VideoJob.id == job_id, VideoJob.status == JobStatus.RUNNING)
            .values(progress=percent, heartbeat_at=datetime.now(UTC))
        )
        db.commit()
        if alive.rowcount == 0:
            raise _NoLongerRunning

    try:
        result, captions = _render_to_storage(db, job_id, on_progress)
    except _NoLongerRunning:
        db.rollback()
        logger.info("renderizacao_interrompida tarefa=%s", job_id)
    except RenderError as exc:
        db.rollback()
        logger.warning("renderizacao_falhou tarefa=%s motivo=%s", job_id, exc)
        _fail(db, job_id, str(exc), exc.detail)
    except Exception as exc:
        db.rollback()
        logger.exception("renderizacao_erro_inesperado tarefa=%s", job_id)
        full = isinstance(exc, OSError) and exc.errno == errno.ENOSPC
        message = (
            "Falta espaço em disco para gerar o vídeo."
            if full
            else "Erro inesperado ao gerar o vídeo. O motivo está nos logs do worker."
        )
        _fail(db, job_id, message, type(exc).__name__)
    else:
        saved = _finish(
            db,
            job_id,
            (JobStatus.RUNNING,),
            status=JobStatus.SUCCEEDED,
            progress=100,
            size_bytes=result.size_bytes,
            sha256=result.sha256,
            width=result.width,
            height=result.height,
            duration_ms=result.duration_ms,
            has_sound=result.has_sound,
            captions=captions,
        )
        if saved:
            _remove_older_previews(db, job_id)
        else:
            job_path(job_id).unlink(missing_ok=True)


def _parallel_scenes() -> int:
    """Cada cena já usa mais de um núcleo: além de três, o ganho some e a memória cresce."""
    return get_settings().render_parallel or min(os.process_cpu_count() or 1, 3)


def _render_to_storage(
    db: Session, job_id: uuid.UUID, on_progress
) -> tuple[RenderResult, list | None]:
    job = db.get(VideoJob, job_id, populate_existing=True)
    spec = VideoSpec.model_validate(job.spec)
    media = load_media(db, spec)
    # A licença pode ter vencido ou mudado enquanto a tarefa esperava na fila.
    if problems := media_problems(spec, media):
        raise RenderError(" ".join(problems))
    with tempfile.TemporaryDirectory(prefix=WORK_PREFIX) as name:
        folder = Path(name)
        try:
            data, captions = _render_input(db, spec, media, folder)
        except VoiceError as exc:
            raise RenderError(str(exc)) from exc
        db.commit()
        small = job.kind == JobKind.EXPORT and spec.resolution == 720
        profile = PROFILES["export720" if small else job.kind]
        rendered, result = render(data, profile, folder, on_progress, _parallel_scenes())
        target = job_path(job_id)
        partial = target.with_suffix(".part")
        try:
            shutil.copyfile(rendered, partial)
            # Troca atômica: a API nunca enxerga um arquivo pela metade.
            partial.replace(target)
        finally:
            partial.unlink(missing_ok=True)
    return result, captions


def _remove_older_previews(db: Session, job_id: uuid.UUID) -> None:
    """Prévias são descartáveis: fica só a mais recente de cada vídeo."""
    job = get_job(db, job_id)
    if job.kind != JobKind.PREVIEW:
        return
    older = db.scalars(
        select(VideoJob).where(
            VideoJob.video_id == job.video_id,
            VideoJob.kind == JobKind.PREVIEW,
            VideoJob.status == JobStatus.SUCCEEDED,
            VideoJob.file_removed_at.is_(None),
            VideoJob.id != job_id,
        )
    ).all()
    for preview in older:
        preview.file_removed_at = datetime.now(UTC)
    db.commit()
    for preview in older:
        job_path(preview.id).unlink(missing_ok=True)


def recover_jobs(db: Session) -> int:
    """Registra como falha o que parou no meio e devolve à fila o que ela perdeu."""
    now = datetime.now(UTC)
    lost = db.scalars(
        select(VideoJob.id).where(
            VideoJob.status == JobStatus.RUNNING, VideoJob.heartbeat_at < now - LOST_AFTER
        )
    ).all()
    message = "A geração foi interrompida, por exemplo ao desligar o sistema. Gere de novo."
    failed = sum(_fail(db, job_id, message) for job_id in lost)
    waiting = db.scalars(
        update(VideoJob)
        .where(VideoJob.status == JobStatus.QUEUED, VideoJob.heartbeat_at < now - REQUEUE_AFTER)
        .values(heartbeat_at=now)
        .returning(VideoJob.id)
    ).all()
    db.commit()
    for job_id in waiting:
        _dispatch(job_id)
    _remove_leftovers()
    return failed


def _remove_leftovers() -> None:
    """Apaga o que uma queda do worker deixou. O prazo passa do tempo máximo de uma tarefa."""
    limit = time.time() - LEFTOVER_AFTER_SECONDS
    for partial in get_settings().video_dir.glob("*.part"):
        if partial.stat().st_mtime < limit:
            partial.unlink(missing_ok=True)
    for folder in Path(tempfile.gettempdir()).glob(f"{WORK_PREFIX}*"):
        if folder.stat().st_mtime < limit:
            shutil.rmtree(folder, ignore_errors=True)
