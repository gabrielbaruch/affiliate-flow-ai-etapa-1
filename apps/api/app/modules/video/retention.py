"""Limpeza automática: apaga do disco o vídeo que já foi publicado, dias depois.

Só arquivos de vídeo deste sistema: o MP4 final, o arquivo enviado pela pessoa e as prévias.
Textos, histórico, produto, endereço da publicação e a biblioteca de mídia nunca entram aqui.
Na dúvida, o arquivo fica.
"""

import logging
import uuid
from collections import defaultdict
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy import exists, select
from sqlalchemy.orm import Session, selectinload

from app.core.errors import ConflictError, FieldError, NotFoundError
from app.modules.auth.models import AdminUser
from app.modules.history.service import Action, EntityType, diff, record
from app.modules.posts.models import PostDraft
from app.modules.posts.networks import NETWORKS, Network
from app.modules.products.models import Product
from app.modules.publishing.models import Publication
from app.modules.video.jobs import file_available, job_path, original_path, unlink_files
from app.modules.video.models import RetentionSetting, Video, VideoJob
from app.modules.video.schemas import JobKind, JobStatus

logger = logging.getLogger(__name__)
DAYS = 7
# Ao ligar, o que já passou do prazo ainda espera: dá tempo de marcar o que fica.
GRACE = timedelta(days=1)
UNRESOLVED = {
    "waiting": "há publicação esperando na fila ou agendada",
    "sending": "há envio em andamento",
    "processing": "a rede ainda está processando",
    "publishing": "há envio em andamento",
    "uncertain": "há um resultado incerto: confira na Central",
    "inbox": "há um rascunho no aplicativo do TikTok sem confirmação",
}
RECENT = 20


@dataclass(frozen=True)
class Candidate:
    job: VideoJob
    product: Product
    published_at: datetime | None
    # Por que o arquivo ainda não pode ser apagado. Vazio: as condições foram atendidas.
    reason: str | None
    delete_on: datetime | None
    size_bytes: int


# --- configuração ---


def _setting(db: Session, *, lock: bool = False) -> RetentionSetting | None:
    query = select(RetentionSetting).execution_options(populate_existing=True)
    return db.scalar(query.with_for_update() if lock else query)


def update_setting(db: Session, actor: AdminUser, enabled: bool, confirmed: bool) -> None:
    if enabled and not confirmed:
        raise FieldError("confirmed", "Confirme que entendeu o que será apagado.")
    setting = _setting(db, lock=True)
    if setting is None:
        setting = RetentionSetting(id=1, enabled=False)
        db.add(setting)
    if setting.enabled != enabled:
        changes = diff({"retention": setting.enabled}, {"retention": enabled})
        setting.enabled = enabled
        setting.enabled_at = datetime.now(UTC) if enabled else None
        entity_id = uuid.uuid5(uuid.NAMESPACE_DNS, "retention")
        label = "Limpeza automática de vídeos publicados"
        record(db, actor, EntityType.INTEGRATION, entity_id, label, Action.UPDATED, changes=changes)
    db.commit()


def set_keep(db: Session, job_id: uuid.UUID, keep: bool) -> None:
    job = db.scalar(select(VideoJob).where(VideoJob.id == job_id).with_for_update())
    if job is None:
        raise NotFoundError("Vídeo não encontrado.")
    if job.file_removed_at is not None:
        raise ConflictError("O arquivo deste vídeo já foi apagado.")
    job.keep_file = keep
    db.commit()


# --- o que pode sair ---


def _label(network: str) -> str:
    return NETWORKS[Network(network)].label


def _confirmed(
    drafts: list[PostDraft], publications: list[Publication]
) -> tuple[datetime | None, str | None]:
    """(última confirmação, motivo para esperar) de um vídeo."""
    for item in publications:
        if item.status in UNRESOLVED:
            return None, f"{_label(item.network)}: {UNRESOLVED[item.status]}"
    published = [item for item in publications if item.status == "published"]

    def solved(failure: Publication) -> bool:
        """Falhou, mas depois saiu na mesma conta ou foi publicada pela pessoa."""
        return any(
            item.post_id == failure.post_id
            and item.connection_id in (failure.connection_id, None)
            and item.created_at > failure.created_at
            for item in published
        )

    for item in publications:
        if item.status in ("failed", "missed") and not solved(item):
            return None, f"{_label(item.network)}: a publicação falhou e ainda não foi refeita"
    done = {item.post_id for item in published}
    for draft in drafts:
        if draft.id not in done:
            return None, f"{_label(draft.network)}: ainda não foi publicado"
    if not published:
        return None, "ainda não foi publicado"
    return max(item.finished_at for item in published), None


def _size(job_id: uuid.UUID) -> int:
    paths = (job_path(job_id), original_path(job_id))
    return sum(path.stat().st_size for path in paths if path.is_file())


def candidates(db: Session, job_id: uuid.UUID | None = None) -> list[Candidate]:
    """MP4 finais guardados que têm rascunho ou publicação, e a situação de cada um."""
    query = (
        select(VideoJob, Product)
        .join(Video, Video.id == VideoJob.video_id)
        .join(Product, Product.id == Video.product_id)
        .where(
            VideoJob.kind == JobKind.EXPORT,
            VideoJob.status == JobStatus.SUCCEEDED,
            VideoJob.file_removed_at.is_(None),
            exists().where(PostDraft.video_job_id == VideoJob.id)
            | exists().where(Publication.video_job_id == VideoJob.id),
        )
        .options(selectinload(VideoJob.video))
        .order_by(VideoJob.created_at)
        .execution_options(populate_existing=True)
    )
    if job_id:
        query = query.where(VideoJob.id == job_id)
    rows = [(job, product) for job, product in db.execute(query) if file_available(job)]
    ids = [job.id for job, _ in rows]
    drafts, publications = defaultdict(list), defaultdict(list)
    for draft in db.scalars(
        select(PostDraft).where(PostDraft.video_job_id.in_(ids), PostDraft.deleted_at.is_(None))
    ):
        drafts[draft.video_job_id].append(draft)
    for item in db.scalars(
        select(Publication)
        .where(Publication.video_job_id.in_(ids))
        .execution_options(populate_existing=True)
    ):
        publications[item.video_job_id].append(item)
    setting = _setting(db)
    found = []
    for job, product in rows:
        published_at, reason = _confirmed(drafts[job.id], publications[job.id])
        delete_on = None
        if reason is None and setting and setting.enabled and not job.keep_file:
            delete_on = max(published_at + timedelta(days=DAYS), setting.enabled_at + GRACE)
        found.append(Candidate(job, product, published_at, reason, delete_on, _size(job.id)))
    return found


def panel(db: Session) -> dict:
    setting = _setting(db)
    removed = db.scalars(
        select(VideoJob)
        .where(VideoJob.removal_reason == "retention", VideoJob.kind == JobKind.EXPORT)
        .options(selectinload(VideoJob.video))
        .order_by(VideoJob.file_removed_at.desc())
        .limit(RECENT)
    )
    return {
        "enabled": bool(setting and setting.enabled),
        "enabled_at": setting.enabled_at if setting else None,
        "days": DAYS,
        "items": [
            {
                "id": item.job.id,
                "video": item.job.video,
                "product_name": item.product.name,
                "size_bytes": item.size_bytes,
                "published_at": item.published_at,
                "reason": item.reason,
                "keep": item.job.keep_file,
                "delete_on": item.delete_on,
            }
            for item in candidates(db)
        ],
        "removed": [
            {"id": job.id, "video": job.video, "removed_at": job.file_removed_at} for job in removed
        ],
    }


# --- limpeza ---


def clean(db: Session) -> int:
    """Apaga o que venceu. Cada vídeo é conferido outra vez, com o produto travado."""
    now = datetime.now(UTC)
    due = [
        (item.job.id, item.product.id)
        for item in candidates(db)
        if item.delete_on and item.delete_on <= now
    ]
    db.commit()
    return sum(_clean_one(db, job_id, product_id, now) for job_id, product_id in due)


def _clean_one(db: Session, job_id: uuid.UUID, product_id: uuid.UUID, now: datetime) -> bool:
    # Quem desliga a limpeza, marca Manter ou pede publicação espera esta conferência.
    _setting(db, lock=True)
    db.execute(select(Product.id).where(Product.id == product_id).with_for_update())
    db.execute(select(VideoJob.id).where(VideoJob.id == job_id).with_for_update())
    current = next(iter(candidates(db, job_id)), None)
    if current is None or current.delete_on is None or current.delete_on > now:
        db.rollback()
        return False
    job = current.job
    previews = db.scalars(
        select(VideoJob).where(
            VideoJob.video_id == job.video_id,
            VideoJob.kind == JobKind.PREVIEW,
            VideoJob.status == JobStatus.SUCCEEDED,
            VideoJob.revision <= job.revision,
            VideoJob.file_removed_at.is_(None),
        )
    ).all()
    freed = current.size_bytes + sum(_size(preview.id) for preview in previews)
    for item in (job, *previews):
        item.file_removed_at, item.removal_reason = now, "retention"
    megabytes = f"{freed / 1024 / 1024:.1f} MB".replace(".", ",")
    record(
        db,
        None,
        EntityType.VIDEO,
        job.video_id,
        job.video.title,
        Action.UPDATED,
        product_id=product_id,
        changes={
            "file": {
                "from": megabytes,
                "to": f"apagado pela limpeza automática, {DAYS} dias após a publicação",
            }
        },
    )
    db.commit()
    for item in (job, *previews):
        unlink_files(item.id)
    logger.info("video_publicado_apagado tarefa=%s bytes=%s", job_id, freed)
    return True
