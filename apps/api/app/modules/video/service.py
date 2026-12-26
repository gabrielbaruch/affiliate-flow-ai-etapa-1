import uuid
from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload, selectinload

from app.core.errors import ConflictError, FieldError, NotFoundError
from app.core.types import fold
from app.modules.auth.models import AdminUser
from app.modules.content.brief import build_brief
from app.modules.content.claims import Issue, IssueKind, find_issues
from app.modules.content.models import Content, ContentVersion
from app.modules.history.service import Action, EntityType, record
from app.modules.media.models import MediaAsset, media_products
from app.modules.media.service import fill_details
from app.modules.products.models import Product
from app.modules.products.service import get_active_product
from app.modules.video.models import Video
from app.modules.video.schemas import VideoCreate, VideoSpec, VideoUpdate
from app.modules.video.storyboard import build_scenes
from app.modules.video.templates import TEMPLATES

# Folga para arredondamentos na duração do áudio.
NARRATION_SLACK_SECONDS = 0.2


@dataclass(frozen=True)
class VideoState:
    video: Video
    spec: VideoSpec
    media: dict[uuid.UUID, MediaAsset]
    issues: list[Issue]
    problems: list[str]


# --- leitura ---


def list_videos(
    db: Session,
    *,
    q: str | None,
    product_id: uuid.UUID | None,
    deleted: bool,
    page: int,
    page_size: int,
) -> tuple[list[Video], int]:
    query = (
        select(Video)
        .join(Product, Product.id == Video.product_id)
        .where(
            Video.deleted_at.is_not(None) if deleted else Video.deleted_at.is_(None),
            Product.deleted_at.is_(None),
        )
    )
    if q:
        for word in fold(q).split():
            query = query.where(Video.search_text.contains(word, autoescape=True))
    if product_id:
        query = query.where(Video.product_id == product_id)
    total = db.scalar(select(func.count()).select_from(query.subquery()))
    rows = db.scalars(
        query.options(selectinload(Video.product))
        .order_by(Video.updated_at.desc(), Video.id)
        .limit(page_size)
        .offset((page - 1) * page_size)
    )
    return list(rows), total


def load_media(db: Session, spec: VideoSpec) -> dict[uuid.UUID, MediaAsset]:
    wanted = {scene.media_id for scene in spec.scenes} | {spec.narration_id, spec.soundtrack_id}
    rows = db.scalars(
        select(MediaAsset)
        .where(MediaAsset.id.in_(wanted - {None}))
        .execution_options(populate_existing=True)
    )
    return {media.id: media for media in rows}


def media_problems(spec: VideoSpec, media: dict[uuid.UUID, MediaAsset]) -> list[str]:
    """Regras de uso de cada mídia. Conferidas ao pedir o vídeo e de novo ao gerá-lo."""
    problems = []

    def check(where: str, media_id: uuid.UUID | None) -> MediaAsset | None:
        item = media.get(media_id) if media_id else None
        if item is None:
            return None
        if item.deleted_at is not None:
            problems.append(f"{where}: a mídia “{item.title}” foi excluída.")
        elif item.license_expired:
            problems.append(f"{where}: a licença de “{item.title}” venceu.")
        elif item.kind != "image" and item.duration_ms is None:
            problems.append(f"{where}: o arquivo “{item.title}” está danificado.")
        else:
            return item
        return None

    for number, scene in enumerate(spec.scenes, start=1):
        item = check(f"Cena {number}", scene.media_id)
        if item and item.kind == "video" and scene.clip_start * 1000 >= item.duration_ms:
            problems.append(f"Cena {number}: o início do corte passa do fim do vídeo.")

    narration = check("Narração", spec.narration_id)
    if narration and narration.duration_ms / 1000 > spec.seconds + NARRATION_SLACK_SECONDS:
        problems.append(
            f"A narração tem {_br(narration.duration_ms / 1000)} s e as cenas somam"
            f" {_br(spec.seconds)} s. Aumente a duração das cenas."
        )
    soundtrack = check("Trilha", spec.soundtrack_id)
    if soundtrack and not soundtrack.license_proven:
        problems.append(
            f"Trilha: envie o comprovante da licença de “{soundtrack.title}” na biblioteca."
        )
    return problems


def _br(value: float) -> str:
    return f"{value:.1f}".replace(".", ",")


def _find_issues(product: Product, spec: VideoSpec) -> list[Issue]:
    """Mesma verificação da fábrica de conteúdo, sobre o que aparece escrito no vídeo."""
    texts = {}
    for number, scene in enumerate(spec.scenes, start=1):
        texts[f"scenes.{number}.text"] = scene.text
        texts[f"scenes.{number}.caption"] = scene.caption
    issues = [
        issue
        for issue in find_issues(texts, [], build_brief(product).facts)
        if issue.kind is not IssueKind.DISCLOSURE
    ]
    if not spec.disclosure:
        issues.append(
            Issue(
                kind=IssueKind.DISCLOSURE,
                field="disclosure",
                excerpt="",
                message="O vídeo está sem o aviso “Publicidade”.",
            )
        )
    return issues


def _describe(issues: list[Issue]) -> str:
    found = [
        f"“{issue.excerpt}”" if issue.excerpt else "sem aviso de publicidade" for issue in issues
    ]
    more = f" e mais {len(found) - 5}" if len(found) > 5 else ""
    return ", ".join(found[:5]) + more


def get_state(db: Session, video_id: uuid.UUID) -> VideoState:
    """Devolve também vídeos excluídos, para consulta e restauração."""
    video = db.scalar(
        select(Video)
        .join(Product, Product.id == Video.product_id)
        .where(Video.id == video_id, Product.deleted_at.is_(None))
        .options(selectinload(Video.product).joinedload(Product.category))
        .execution_options(populate_existing=True)
    )
    if video is None:
        raise NotFoundError("Vídeo não encontrado.")
    spec = VideoSpec.model_validate(video.spec)
    media = load_media(db, spec)
    issues = _find_issues(video.product, spec)
    problems = media_problems(spec, media)
    if issues and video.claims_confirmed_at is None:
        problems.append("Há textos com alertas. Corrija ou confirme que pode comprovar.")
    return VideoState(video, spec, media, issues, problems)


# --- escrita ---


def _product(db: Session, product_id: uuid.UUID) -> Product:
    get_active_product(db, product_id, lock=True)
    return db.scalar(
        select(Product)
        .where(Product.id == product_id)
        .options(joinedload(Product.category))
        .execution_options(populate_existing=True)
    )


def _record(
    db: Session,
    actor: AdminUser,
    video: Video,
    action: Action,
    revisions: tuple[int | None, int] | None = None,
) -> None:
    changes = {}
    if revisions:
        before, after = revisions
        changes = {"version": {"from": str(before) if before else None, "to": str(after)}}
    record(
        db,
        actor,
        EntityType.VIDEO,
        video.id,
        video.title,
        action,
        product_id=video.product_id,
        changes=changes,
    )


def create_video(db: Session, actor: AdminUser, data: VideoCreate) -> uuid.UUID:
    product = _product(db, data.product_id)
    version = None
    if data.content_id:
        version = db.scalar(
            select(ContentVersion)
            .join(
                Content,
                (Content.id == ContentVersion.content_id)
                & (Content.current_version == ContentVersion.number),
            )
            .where(
                Content.id == data.content_id,
                Content.product_id == product.id,
                Content.deleted_at.is_(None),
            )
        )
        if version is None:
            raise FieldError("content_id", "Conteúdo não encontrado neste produto.")
    media = [
        item
        for item in db.scalars(
            select(MediaAsset)
            .join(media_products, media_products.c.media_id == MediaAsset.id)
            .where(
                media_products.c.product_id == product.id,
                MediaAsset.kind.in_(("image", "video")),
                MediaAsset.deleted_at.is_(None),
            )
            .order_by(MediaAsset.created_at, MediaAsset.id)
        )
        if not item.license_expired
    ]
    for item in media:
        fill_details(db, item)
    media = [item for item in media if item.kind == "image" or item.duration_ms]

    template = TEMPLATES[data.template]
    spec = VideoSpec(
        template=data.template, scenes=build_scenes(product.name, version, media, template)
    )
    title = version.title if version else product.name
    video = Video(
        id=uuid.uuid4(),
        product_id=product.id,
        content_id=data.content_id,
        title=title,
        spec=spec.model_dump(mode="json"),
        revision=1,
        # O texto é o mesmo que o usuário já confirmou no conteúdo.
        claims_confirmed_at=version.claims_confirmed_at if version else None,
        search_text=fold(f"{title} {product.name}"),
    )
    db.add(video)
    db.flush()
    _record(db, actor, video, Action.CREATED, (None, 1))
    db.commit()
    return video.id


def lock_video(db: Session, video_id: uuid.UUID, *, deleted: bool = False) -> Video:
    product_id = db.scalar(select(Video.product_id).where(Video.id == video_id))
    if product_id is None:
        raise NotFoundError("Vídeo não encontrado.")
    get_active_product(db, product_id, lock=True)
    video = db.scalar(select(Video).where(Video.id == video_id).with_for_update())
    if deleted and video.deleted_at is None:
        raise ConflictError("O vídeo não está excluído.")
    if not deleted and video.deleted_at is not None:
        raise NotFoundError("Vídeo não encontrado.")
    return video


def _check_references(db: Session, spec: VideoSpec) -> None:
    media = load_media(db, spec)

    def check(field: str, media_id: uuid.UUID | None, kinds: set[str], message: str) -> None:
        if media_id and (media_id not in media or media[media_id].kind not in kinds):
            raise FieldError(field, message)

    for number, scene in enumerate(spec.scenes, start=1):
        message = f"Cena {number}: escolha uma imagem ou um vídeo da biblioteca."
        check("media_id", scene.media_id, {"image", "video"}, message)
    message = "Escolha um áudio da biblioteca."
    check("narration_id", spec.narration_id, {"audio"}, message)
    check("soundtrack_id", spec.soundtrack_id, {"audio"}, message)
    for item in media.values():
        fill_details(db, item)


def update_video(db: Session, actor: AdminUser, video_id: uuid.UUID, data: VideoUpdate) -> None:
    video = lock_video(db, video_id)
    if video.revision != data.base_revision:
        raise ConflictError(
            f"Este vídeo já está na versão {video.revision}. Recarregue a página antes de salvar."
        )
    _check_references(db, data.spec)
    spec = data.spec.model_dump(mode="json")
    issues = _find_issues(_product(db, video.product_id), data.spec)
    if issues and not data.claims_confirmed:
        raise FieldError(
            "claims_confirmed",
            f"O texto tem alertas: {_describe(issues)}."
            " Corrija ou confirme que pode comprovar o que escreveu.",
        )
    confirmed_at = datetime.now(UTC) if issues else None
    if (data.title, spec) != (video.title, video.spec):
        video.title = data.title
        video.spec = spec
        video.revision += 1
        product_name = db.scalar(select(Product.name).where(Product.id == video.product_id))
        video.search_text = fold(f"{data.title} {product_name}")
        _record(db, actor, video, Action.UPDATED, (video.revision - 1, video.revision))
        video.claims_confirmed_at = confirmed_at
    elif issues and video.claims_confirmed_at is None:
        # Vídeo montado de um conteúdo sem confirmação: aceita confirmar sem editar.
        video.claims_confirmed_at = confirmed_at
    db.commit()


def delete_video(db: Session, actor: AdminUser, video_id: uuid.UUID) -> None:
    video = lock_video(db, video_id)
    video.deleted_at = datetime.now(UTC)
    _record(db, actor, video, Action.DELETED)
    db.commit()


def restore_video(db: Session, actor: AdminUser, video_id: uuid.UUID) -> None:
    video = lock_video(db, video_id, deleted=True)
    video.deleted_at = None
    _record(db, actor, video, Action.RESTORED)
    db.commit()
