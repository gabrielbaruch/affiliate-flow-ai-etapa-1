"""Vídeo pronto: recebe em partes, confere, associa a um produto e entrega à publicação.

Depois de associado, ele é um Video com um MP4 final como os do estúdio. Aprovação, trava
contra repetição, pacote e envio às redes são os que já existiam.
"""

import errno
import hashlib
import logging
import os
import shutil
import time
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session, selectinload

from app.core.config import get_settings
from app.core.errors import ConflictError, FieldError, NotFoundError
from app.core.types import fold
from app.modules.ads import script
from app.modules.ads.analysis import build_insight
from app.modules.auth.models import AdminUser
from app.modules.content.brief import build_brief
from app.modules.history.service import Action, EntityType, diff, record
from app.modules.media.files import detect_audio_video
from app.modules.posts import service as posts
from app.modules.posts.models import PostDraft
from app.modules.posts.schemas import PostCreate
from app.modules.products.models import Product
from app.modules.products.service import get_active_product
from app.modules.publishing.models import Publication
from app.modules.uploads.convert import Prepared, VideoProblem, prepare
from app.modules.uploads.models import UploadedVideo
from app.modules.uploads.schemas import (
    DescriptionRequest,
    Measures,
    PrepareRequest,
    UploadCreate,
)
from app.modules.uploads.watching import watcher
from app.modules.video.jobs import file_available, job_path, original_path, unlink_files
from app.modules.video.models import Video, VideoJob
from app.modules.video.schemas import JobKind, JobStatus
from app.modules.video.service import load_product
from app.worker.celery_app import celery_app

logger = logging.getLogger(__name__)
PROCESS_TASK = "uploads.process"
MAX_BYTES = 300 * 1024 * 1024
PART_BYTES = 8 * 1024 * 1024
FREE_MARGIN = 500 * 1024 * 1024
SIGNATURE_BYTES = 4096
HEARTBEAT_SECONDS = 1
LOST_AFTER = timedelta(minutes=3)
REQUEUE_AFTER = timedelta(minutes=10)
FINISHED = ("published", "failed", "missed", "canceled")
FORMATS = "Envie um vídeo MP4, MOV ou WebM."


class _NoLongerRunning(Exception):
    """Excluído ou dado como perdido enquanto era preparado."""


# --- leitura ---


def _load(db: Session, upload_id: uuid.UUID, *, lock: bool = False) -> UploadedVideo:
    query = (
        select(UploadedVideo)
        .where(UploadedVideo.id == upload_id)
        .options(selectinload(UploadedVideo.product))
        .execution_options(populate_existing=True)
    )
    upload = db.scalar(query.with_for_update() if lock else query)
    if upload is None:
        raise NotFoundError("Vídeo não encontrado.")
    return upload


def _lock(db: Session, upload_id: uuid.UUID) -> UploadedVideo:
    upload = _load(db, upload_id, lock=True)
    if upload.deleted_at is not None:
        raise NotFoundError("Este vídeo foi excluído.")
    return upload


def get_upload(db: Session, upload_id: uuid.UUID) -> UploadedVideo:
    return _load(db, upload_id)


def list_uploads(db: Session, *, page: int, page_size: int) -> tuple[list[UploadedVideo], int]:
    query = select(UploadedVideo).where(UploadedVideo.deleted_at.is_(None))
    total = db.scalar(select(func.count()).select_from(query.subquery()))
    rows = db.scalars(
        query.options(selectinload(UploadedVideo.product))
        .order_by(UploadedVideo.created_at.desc(), UploadedVideo.id)
        .limit(page_size)
        .offset((page - 1) * page_size)
    )
    return list(rows), total


def _posts(db: Session, ids: list[uuid.UUID]) -> dict[uuid.UUID, list[dict]]:
    """Rascunhos de cada vídeo, com a publicação mais recente de cada um."""
    drafts = db.scalars(
        select(PostDraft)
        .where(PostDraft.video_job_id.in_(ids), PostDraft.deleted_at.is_(None))
        .order_by(PostDraft.created_at, PostDraft.network)
    ).all()
    latest = {
        item.post_id: item
        for item in db.scalars(
            select(Publication)
            .where(Publication.post_id.in_([draft.id for draft in drafts]))
            .order_by(Publication.created_at)
        )
    }
    found: dict[uuid.UUID, list[dict]] = {}
    for draft in drafts:
        found.setdefault(draft.video_job_id, []).append(
            {
                "id": draft.id,
                "network": draft.network,
                "status": draft.status,
                "publication": latest.get(draft.id),
            }
        )
    return found


def _available(db: Session, upload: UploadedVideo) -> bool:
    if upload.status != "ready" or upload.deleted_at is not None:
        return False
    if job := db.get(VideoJob, upload.id):
        return file_available(job)
    return job_path(upload.id).is_file()


def describe(db: Session, uploads: list[UploadedVideo]) -> list[dict]:
    drafts = _posts(db, [upload.id for upload in uploads])
    hashes = [upload.source_sha256 for upload in uploads if upload.source_sha256]
    first = {
        sha: found
        for sha, found in db.execute(
            select(UploadedVideo.source_sha256, UploadedVideo.id)
            .where(UploadedVideo.source_sha256.in_(hashes), UploadedVideo.deleted_at.is_(None))
            .order_by(UploadedVideo.created_at.desc())
        )
    }
    return [
        {
            **{key: getattr(upload, key) for key in UploadedVideo.__table__.columns.keys()},
            "product": upload.product,
            "file_available": _available(db, upload),
            "same_as": other
            if (other := first.get(upload.source_sha256)) and other != upload.id
            else None,
            "posts": drafts.get(upload.id, []),
        }
        for upload in uploads
    ]


def file_path(db: Session, upload_id: uuid.UUID) -> Path:
    upload = get_upload(db, upload_id)
    if not _available(db, upload):
        raise NotFoundError("Arquivo não encontrado.")
    return job_path(upload.id)


# --- envio em partes ---


def _record(
    db: Session,
    actor: AdminUser | None,
    upload: UploadedVideo,
    action: Action,
    changes: dict | None = None,
) -> None:
    record(
        db,
        actor,
        EntityType.VIDEO,
        upload.id,
        upload.title,
        action,
        product_id=upload.product_id,
        changes=changes,
    )


def start(db: Session, actor: AdminUser, data: UploadCreate) -> UploadedVideo:
    """Começa um envio ou devolve o que ficou pela metade com o mesmo arquivo."""
    if data.size_bytes > MAX_BYTES:
        raise FieldError("file", f"O vídeo passa de {MAX_BYTES // 1024 // 1024} MB.")
    if not data.rights_confirmed:
        raise FieldError(
            "rights_confirmed", "Confirme que o vídeo é seu ou que você tem autorização."
        )
    identity = f"{data.filename}|{data.size_bytes}|{data.modified}"
    fingerprint = hashlib.sha256(identity.encode()).hexdigest()
    unfinished = db.scalar(
        select(UploadedVideo.id)
        .where(
            UploadedVideo.fingerprint == fingerprint,
            UploadedVideo.status == "uploading",
            UploadedVideo.deleted_at.is_(None),
        )
        .order_by(UploadedVideo.created_at.desc())
        .limit(1)
    )
    if unfinished:
        return get_upload(db, unfinished)
    # O enviado e o convertido convivem até a limpeza.
    if shutil.disk_usage(get_settings().video_dir).free < 2 * data.size_bytes + FREE_MARGIN:
        raise ConflictError("Falta espaço em disco para receber este vídeo.")
    upload = UploadedVideo(
        id=uuid.uuid4(),
        filename=data.filename,
        title=(Path(data.filename).stem or data.filename)[:200],
        fingerprint=fingerprint,
        size_bytes=data.size_bytes,
        received_bytes=0,
        status="uploading",
        progress=0,
        about="",
        caption="",
        hashtags=[],
        actor_id=actor.id,
        rights_confirmed_at=datetime.now(UTC),
    )
    db.add(upload)
    db.commit()
    return get_upload(db, upload.id)


def _discard(db: Session, upload: UploadedVideo) -> None:
    """Desiste de um envio recusado: nada dele fica guardado."""
    upload.deleted_at = datetime.now(UTC)
    db.commit()
    unlink_files(upload.id)


def add_part(db: Session, upload_id: uuid.UUID, offset: int, content: bytes) -> UploadedVideo:
    """Grava a parte e só depois avança a contagem. Repetir uma parte não estraga nada."""
    upload = _lock(db, upload_id)
    if upload.status != "uploading":
        raise ConflictError("Este vídeo já foi recebido.")
    path = original_path(upload.id)
    stored = path.stat().st_size if path.is_file() else 0
    if stored < upload.received_bytes:
        # O arquivo não acompanhou o banco, por exemplo após restaurar uma cópia antiga.
        upload.received_bytes = 0
    if offset != upload.received_bytes:
        # Resposta perdida ou outra aba: quem envia continua de onde o servidor parou.
        db.commit()
        return get_upload(db, upload.id)
    if not content:
        raise FieldError("file", "A parte chegou vazia.")
    if offset + len(content) > upload.size_bytes:
        raise FieldError("file", "O arquivo é maior do que o informado. Envie de novo.")
    if offset == 0:
        found = detect_audio_video(content[:SIGNATURE_BYTES])
        if found is None or found[0] != "video":
            _discard(db, upload)
            raise FieldError("file", f"Este arquivo não é um vídeo aceito. {FORMATS}")
        upload.content_type = found[1]
    try:
        with path.open("r+b" if stored and offset else "wb") as target:
            target.seek(offset)
            target.write(content)
            target.truncate()
            target.flush()
            os.fsync(target.fileno())
    except OSError as exc:
        db.rollback()
        logger.error("envio_nao_gravado id=%s tipo=%s", upload_id, type(exc).__name__)
        raise ConflictError(
            "Falta espaço em disco. O que já chegou está guardado."
            if exc.errno == errno.ENOSPC
            else "Não foi possível gravar o vídeo. Tente de novo."
        ) from exc
    upload.received_bytes = offset + len(content)
    upload.heartbeat_at = datetime.now(UTC)
    db.commit()
    return get_upload(db, upload.id)


def _queue(db: Session, upload: UploadedVideo) -> None:
    upload.status = "queued"
    upload.progress = 0
    upload.error_message = upload.error_detail = None
    upload.heartbeat_at = datetime.now(UTC)
    db.commit()
    _dispatch(upload.id)


def _dispatch(upload_id: uuid.UUID) -> None:
    try:
        celery_app.send_task(PROCESS_TASK, args=[str(upload_id)], retry=False)
    except Exception as exc:
        # Continua na fila: recover() a devolve quando o Redis voltar.
        logger.error("fila_indisponivel envio=%s tipo=%s", upload_id, type(exc).__name__)


def complete(db: Session, actor: AdminUser, upload_id: uuid.UUID) -> UploadedVideo:
    upload = _lock(db, upload_id)
    if upload.status == "uploading":
        path = original_path(upload.id)
        stored = path.stat().st_size if path.is_file() else 0
        if upload.received_bytes != upload.size_bytes or stored != upload.size_bytes:
            raise ConflictError("O vídeo ainda não chegou inteiro. Continue o envio.")
        _record(db, actor, upload, Action.CREATED, diff({}, {"origin": "upload"}))
        _queue(db, upload)
    return get_upload(db, upload_id)


def retry(db: Session, upload_id: uuid.UUID) -> UploadedVideo:
    upload = _lock(db, upload_id)
    if upload.status != "failed":
        raise ConflictError("Este vídeo não está com falha. Recarregue a página.")
    if not original_path(upload.id).is_file():
        raise ConflictError("O arquivo enviado não está mais guardado. Envie de novo.")
    _queue(db, upload)
    return get_upload(db, upload_id)


# --- preparo, no worker ---


def _set(db: Session, upload_id: uuid.UUID, only: tuple[str, ...], **values) -> bool:
    changed = db.execute(
        update(UploadedVideo)
        .where(
            UploadedVideo.id == upload_id,
            UploadedVideo.status.in_(only),
            UploadedVideo.deleted_at.is_(None),
        )
        .values(heartbeat_at=datetime.now(UTC), **values)
        .execution_options(synchronize_session=False)
    )
    db.commit()
    return changed.rowcount == 1


def _sha256(path: Path) -> str:
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def process(db: Session, upload_id: uuid.UUID) -> None:
    if not _set(db, upload_id, ("queued",), status="processing", progress=0):
        # Mensagem repetida ou vídeo excluído antes de começar.
        return
    last_beat = 0.0

    def on_progress(percent: int) -> None:
        nonlocal last_beat
        if time.monotonic() - last_beat < HEARTBEAT_SECONDS:
            return
        last_beat = time.monotonic()
        if not _set(db, upload_id, ("processing",), progress=percent):
            raise _NoLongerRunning

    # Outro nome: a API nunca enxerga um arquivo pela metade, e a sobra de uma queda é limpa.
    partial = job_path(upload_id).with_suffix(".part")
    try:
        upload = get_upload(db, upload_id)
        content_type, source = upload.content_type, original_path(upload_id)
        db.commit()
        source_sha256 = _sha256(source)
        prepared = prepare(source, content_type, partial, on_progress)
        measures = _measures(partial, prepared)
        # Troca antes de gravar "pronto": a tela só oferece o que existe.
        partial.replace(job_path(upload_id))
        ready = _set(
            db,
            upload_id,
            ("processing",),
            status="ready",
            progress=100,
            source_sha256=source_sha256,
            converted=prepared.converted,
            result=measures.model_dump(),
        )
        if not ready:
            raise _NoLongerRunning
    except _NoLongerRunning:
        db.rollback()
        logger.info("preparo_interrompido envio=%s", upload_id)
        if db.scalar(select(UploadedVideo.status).where(UploadedVideo.id == upload_id)) != "ready":
            job_path(upload_id).unlink(missing_ok=True)
    except VideoProblem as exc:
        db.rollback()
        logger.warning("preparo_falhou envio=%s motivo=%s", upload_id, exc)
        _fail(db, upload_id, str(exc), exc.detail)
    except Exception as exc:
        db.rollback()
        logger.exception("preparo_erro_inesperado envio=%s", upload_id)
        full = isinstance(exc, OSError) and exc.errno == errno.ENOSPC
        message = (
            "Falta espaço em disco para preparar o vídeo."
            if full
            else "Erro inesperado ao preparar o vídeo. O motivo está nos logs do worker."
        )
        _fail(db, upload_id, message, type(exc).__name__)
    else:
        _link_if_chosen(db, upload_id)
    finally:
        partial.unlink(missing_ok=True)


def _measures(path: Path, prepared: Prepared) -> Measures:
    return Measures(
        size_bytes=path.stat().st_size,
        sha256=_sha256(path),
        width=prepared.width,
        height=prepared.height,
        duration_ms=prepared.duration_ms,
        has_sound=prepared.has_sound,
    )


def _fail(db: Session, upload_id: uuid.UUID, message: str, detail: str = "") -> bool:
    return _set(
        db,
        upload_id,
        ("queued", "processing"),
        status="failed",
        error_message=message[:500],
        error_detail=detail or None,
    )


def recover(db: Session) -> int:
    """Explica o que parou no meio e devolve à fila o que ela perdeu. Nada é apagado."""
    now = datetime.now(UTC)

    def stopped(status: str, after: timedelta) -> list[uuid.UUID]:
        return db.scalars(
            select(UploadedVideo.id).where(
                UploadedVideo.status == status,
                UploadedVideo.heartbeat_at < now - after,
                UploadedVideo.deleted_at.is_(None),
            )
        ).all()

    message = "O preparo foi interrompido, por exemplo ao desligar o sistema. Tente de novo."
    failed = sum(_fail(db, upload_id, message) for upload_id in stopped("processing", LOST_AFTER))
    for upload_id in stopped("queued", REQUEUE_AFTER):
        if _set(db, upload_id, ("queued",)):
            _dispatch(upload_id)
    return failed


# --- produto ---


def _link(db: Session, actor: AdminUser | None, upload: UploadedVideo, product: Product) -> None:
    """Cria o vídeo e o MP4 final a partir do arquivo pronto. Quem chama travou os dois."""
    now = datetime.now(UTC)
    video = Video(
        id=upload.id,
        product_id=product.id,
        origin="upload",
        title=upload.title,
        spec={},
        revision=1,
        search_text=fold(f"{upload.title} {product.name}"),
    )
    db.add(video)
    db.flush()
    db.add(
        VideoJob(
            id=upload.id,
            video_id=video.id,
            kind=JobKind.EXPORT,
            status=JobStatus.SUCCEEDED,
            progress=100,
            revision=1,
            spec={},
            media=[],
            started_at=now,
            finished_at=now,
            **upload.result,
        )
    )
    db.flush()
    upload.video_id = video.id
    _record(db, actor, upload, Action.UPDATED, diff({}, {"product": product.name}))


def _link_if_chosen(db: Session, upload_id: uuid.UUID) -> None:
    """O produto pode ter sido escolhido enquanto o vídeo era preparado."""
    product_id = get_upload(db, upload_id).product_id
    db.commit()
    if product_id is None:
        return
    try:
        product = get_active_product(db, product_id, lock=True)
        upload = _lock(db, upload_id)
        if upload.product_id == product_id and upload.video_id is None:
            actor = db.get(AdminUser, upload.actor_id) if upload.actor_id else None
            _link(db, actor, upload, product)
        db.commit()
    except NotFoundError:
        # Produto ou vídeo excluído nesse meio-tempo: fica esperando outra escolha.
        db.rollback()


def choose_product(
    db: Session, actor: AdminUser, upload_id: uuid.UUID, product_id: uuid.UUID
) -> UploadedVideo:
    product = get_active_product(db, product_id, lock=True)
    upload = _lock(db, upload_id)
    if upload.product_id != product_id or (upload.status == "ready" and not upload.video_id):
        before = upload.product.name if upload.product else None
        if upload.video_id and db.scalar(
            select(PostDraft.id).where(PostDraft.video_job_id == upload.id).limit(1)
        ):
            raise ConflictError(
                "Este vídeo já tem rascunho de publicação com o produto atual."
                " Para usar outro produto, envie o vídeo de novo."
            )
        upload.product_id = product.id
        # Os textos falavam do produto anterior.
        upload.caption, upload.hashtags = "", []
        if upload.video_id:
            video = db.get(Video, upload.video_id)
            video.product_id = product.id
            video.search_text = fold(f"{upload.title} {product.name}")
            changes = diff({"product": before}, {"product": product.name})
            _record(db, actor, upload, Action.UPDATED, changes)
        elif upload.status == "ready":
            _link(db, actor, upload, product)
        db.commit()
    return get_upload(db, upload_id)


# --- descrição e publicação ---


def write_description(
    db: Session, upload_id: uuid.UUID, data: DescriptionRequest
) -> tuple[str, list[str]]:
    """Dados do produto e o que a pessoa contou do vídeo. O sistema não assiste ao vídeo."""
    upload = _lock(db, upload_id)
    if upload.product_id is None:
        raise ConflictError("Escolha o produto antes de gerar a descrição.")
    insight = build_insight(build_brief(load_product(db, upload.product_id)))
    fields = script.description(insight, data.variant)
    caption, about = fields.caption, data.about
    if not about and (reader := watcher()) and _available(db, upload):
        about = reader.describe(job_path(upload.id))[:300]
    if about:
        opening, rest = caption.split("\n\n", 1)
        caption = f"{opening}\n\nNo vídeo: {about.rstrip(' .')}.\n\n{rest}"
    upload.about, upload.caption, upload.hashtags = about, caption, fields.hashtags
    db.commit()
    return caption, fields.hashtags


def prepare_posts(
    db: Session, actor: AdminUser, upload_id: uuid.UUID, data: PrepareRequest
) -> list[uuid.UUID]:
    """Um rascunho por rede, para revisar e aprovar. Nada é enviado aqui."""
    upload = _lock(db, upload_id)
    if upload.status != "ready":
        raise ConflictError("Espere o vídeo ficar pronto.")
    if upload.product_id is None:
        raise ConflictError("Escolha o produto antes de preparar a publicação.")
    if not _available(db, upload):
        raise ConflictError("O arquivo deste vídeo não está mais guardado. Envie de novo.")
    product_id = upload.product_id
    upload.caption, upload.hashtags = data.caption, data.hashtags
    # create_posts trava o produto primeiro; soltar aqui mantém a mesma ordem em todo lugar.
    db.commit()
    request = PostCreate(
        product_id=product_id,
        networks=data.networks,
        video_job_id=upload_id,
        link_id=data.link_id,
        allow_repeated=data.allow_repeated,
    )
    return posts.create_posts(db, actor, request, text=(data.caption, data.hashtags))


# --- exclusão ---


def delete(db: Session, actor: AdminUser, upload_id: uuid.UUID) -> None:
    """A pessoa pediu e confirmou: apaga o arquivo. O registro e o histórico continuam."""
    product_id = get_upload(db, upload_id).product_id
    if product_id:
        # Mesma trava de quem cria rascunho ou publicação deste produto.
        db.execute(select(Product.id).where(Product.id == product_id).with_for_update())
    upload = _lock(db, upload_id)
    if upload.product_id != product_id:
        raise ConflictError("O produto mudou em outra aba. Recarregue a página.")
    if db.scalar(
        select(PostDraft.id)
        .where(PostDraft.video_job_id == upload.id, PostDraft.deleted_at.is_(None))
        .limit(1)
    ):
        raise ConflictError("Este vídeo tem rascunho de publicação. Exclua o rascunho antes.")
    if db.scalar(
        select(Publication.id)
        .where(Publication.video_job_id == upload.id, Publication.status.not_in(FINISHED))
        .limit(1)
    ):
        raise ConflictError("Há uma publicação deste vídeo sem resultado. Veja na Central.")
    now = datetime.now(UTC)
    was_uploading = upload.status == "uploading"
    upload.deleted_at = now
    if upload.video_id:
        db.get(Video, upload.video_id).deleted_at = now
        job = db.get(VideoJob, upload.id)
        if job.file_removed_at is None:
            job.file_removed_at, job.removal_reason = now, "user"
    if not was_uploading:
        _record(db, actor, upload, Action.DELETED)
    db.commit()
    unlink_files(upload_id)
