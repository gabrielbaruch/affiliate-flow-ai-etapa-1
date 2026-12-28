import uuid
from datetime import UTC, date, datetime
from urllib.parse import urlsplit

from sqlalchemy import LargeBinary, delete, func, insert, select
from sqlalchemy.orm import Session, selectinload

from app.core.errors import ConflictError, FieldError, NotFoundError
from app.core.ffmpeg import FfmpegError
from app.core.types import fold
from app.modules.auth.models import AdminUser
from app.modules.history.service import Action, EntityType, diff, record
from app.modules.media.files import inspect_audio_video, process_file, process_proof
from app.modules.media.models import LicenseProof, MediaAsset, media_products
from app.modules.media.schemas import (
    MediaKind,
    MediaLicense,
    MediaMetadata,
    MediaOrigin,
    MediaUpdate,
)
from app.modules.products.models import Product

RIGHTS_FIELDS = {"origin", "source_url", "license", "attribution", "license_expires_on"}


def list_media(
    db: Session,
    *,
    q: str | None,
    kind: MediaKind | None,
    origin: MediaOrigin | None,
    license: MediaLicense | None,
    product_id: uuid.UUID | None,
    deleted: bool,
    page: int,
    page_size: int,
) -> tuple[list[MediaAsset], int]:
    query = select(MediaAsset).where(
        MediaAsset.deleted_at.is_not(None) if deleted else MediaAsset.deleted_at.is_(None)
    )
    if q:
        for word in fold(q).split():
            query = query.where(MediaAsset.search_text.contains(word, autoescape=True))
    if kind:
        query = query.where(MediaAsset.kind == kind)
    if origin:
        query = query.where(MediaAsset.origin == origin)
    if license:
        query = query.where(MediaAsset.license == license)
    if product_id:
        query = query.where(
            select(media_products.c.media_id)
            .where(
                media_products.c.media_id == MediaAsset.id,
                media_products.c.product_id == product_id,
            )
            .exists()
        )
    total = db.scalar(select(func.count()).select_from(query.subquery()))
    rows = db.scalars(
        query.options(selectinload(MediaAsset.products))
        .order_by(MediaAsset.created_at.desc(), MediaAsset.id)
        .limit(page_size)
        .offset((page - 1) * page_size)
    )
    return list(rows), total


def get_media(db: Session, media_id: uuid.UUID) -> MediaAsset:
    """Devolve também mídias excluídas, para consulta e restauração."""
    media = db.scalar(
        select(MediaAsset)
        .where(MediaAsset.id == media_id)
        .options(selectinload(MediaAsset.products))
        .execution_options(populate_existing=True)
    )
    if media is None:
        raise NotFoundError("Mídia não encontrada.")
    return media


def read_file(
    db: Session, media_id: uuid.UUID, *, thumbnail: bool, start: int = 0, length: int | None = None
) -> bytes:
    column = MediaAsset.thumbnail if thumbnail else MediaAsset.content
    if length is not None:
        # O banco devolve só o trecho pedido; o player avança sem baixar o vídeo todo.
        column = func.substring(column, start + 1, length, type_=LargeBinary)
    content = db.scalar(
        select(column).where(MediaAsset.id == media_id, MediaAsset.deleted_at.is_(None))
    )
    if content is None:
        raise NotFoundError("Arquivo não encontrado.")
    return content


def require_file(db: Session, media_id: uuid.UUID) -> None:
    """Confere se o arquivo ainda pode ser visto, sem ler o conteúdo."""
    found = db.scalar(
        select(MediaAsset.id).where(MediaAsset.id == media_id, MediaAsset.deleted_at.is_(None))
    )
    if found is None:
        raise NotFoundError("Arquivo não encontrado.")


def _lock_media(db: Session, media_id: uuid.UUID) -> MediaAsset:
    media = db.scalar(select(MediaAsset).where(MediaAsset.id == media_id).with_for_update())
    if media is None:
        raise NotFoundError("Mídia não encontrada.")
    return media


def _validated(data: MediaMetadata) -> dict:
    values = data.model_dump(exclude={"product_ids", "rights_confirmed"})
    for field in ("source_url", "license_note", "attribution"):
        values[field] = values[field] or None
    if values["source_url"]:
        try:
            parts = urlsplit(values["source_url"])
            valid = parts.scheme in {"https", "http"} and bool(parts.hostname)
        except ValueError:
            valid = False
        if not valid:
            raise FieldError("source_url", "Informe um endereço que comece com https://.")
    if values["license"] == MediaLicense.CC_BY and not values["attribution"]:
        raise FieldError("attribution", "A licença CC BY exige o crédito ao autor.")
    return {
        field: value.value if isinstance(value, MediaOrigin | MediaLicense) else value
        for field, value in values.items()
    }


def _reject_expired(expires_on: date | None) -> None:
    if MediaAsset(license_expires_on=expires_on).license_expired:
        raise FieldError("license_expires_on", "A licença já venceu.")


def _linkable_products(db: Session, product_ids: list[uuid.UUID]) -> dict[uuid.UUID, str]:
    wanted = set(product_ids)
    rows = db.execute(
        select(Product.id, Product.name)
        .where(Product.id.in_(wanted), Product.deleted_at.is_(None))
        .order_by(Product.id)
        .with_for_update(read=True)
    )
    found = {row.id: row.name for row in rows}
    if found.keys() != wanted:
        raise FieldError("product_ids", "Produto não encontrado.")
    return found


def _names(products: dict[uuid.UUID, str]) -> str | None:
    return ", ".join(sorted(products.values())) or None


def _logged(values: dict) -> dict:
    expires = values["license_expires_on"]
    return values | {"license_expires_on": expires.isoformat() if expires else None}


def _record(
    db: Session,
    actor: AdminUser,
    media: MediaAsset,
    action: Action,
    product_ids: set[uuid.UUID],
    changes: dict | None = None,
) -> None:
    """Um evento por produto envolvido, para aparecer no histórico de cada um."""
    for product_id in sorted(product_ids) or [None]:
        record(
            db,
            actor,
            EntityType.MEDIA,
            media.id,
            media.title,
            action,
            product_id=product_id,
            changes=changes,
        )


def _linked_ids(db: Session, media_id: uuid.UUID) -> set[uuid.UUID]:
    return set(
        db.scalars(select(media_products.c.product_id).where(media_products.c.media_id == media_id))
    )


def _search_text(values: dict) -> str:
    parts = (values["title"], values["license_note"], values["attribution"], values["source_url"])
    return fold(" ".join(filter(None, parts)))


def create_media(db: Session, actor: AdminUser, raw: bytes, data: MediaMetadata) -> MediaAsset:
    values = _validated(data)
    _reject_expired(data.license_expires_on)
    processed = process_file(raw)
    products = _linkable_products(db, data.product_ids)
    media = MediaAsset(
        **values,
        id=uuid.uuid4(),
        kind=processed.kind,
        content_type=processed.content_type,
        size_bytes=len(processed.content),
        width=processed.width,
        height=processed.height,
        duration_ms=processed.duration_ms,
        content=processed.content,
        thumbnail=processed.thumbnail,
        rights_confirmed_at=datetime.now(UTC),
        search_text=_search_text(values),
    )
    db.add(media)
    db.flush()
    if products:
        db.execute(
            insert(media_products), [{"media_id": media.id, "product_id": p} for p in products]
        )
    logged = _logged(values) | {"kind": processed.kind, "products": _names(products)}
    _record(db, actor, media, Action.CREATED, set(products), diff({}, logged))
    db.commit()
    return get_media(db, media.id)


def update_media(
    db: Session, actor: AdminUser, media_id: uuid.UUID, data: MediaUpdate
) -> MediaAsset:
    media = _lock_media(db, media_id)
    if media.deleted_at is not None:
        raise NotFoundError("Mídia não encontrada.")
    values = _validated(data)
    before = {field: getattr(media, field) for field in values}
    changes = diff(_logged(before), _logged(values))
    if changes.keys() & RIGHTS_FIELDS:
        if not data.rights_confirmed:
            raise FieldError("rights_confirmed", "Confirme de novo o direito de uso.")
        if "license_expires_on" in changes:
            _reject_expired(data.license_expires_on)

    products = _linkable_products(db, data.product_ids)
    # Vínculos com produtos excluídos ficam guardados para quando forem restaurados.
    current = {
        row.id: row.name
        for row in db.execute(
            select(Product.id, Product.name)
            .join(media_products, media_products.c.product_id == Product.id)
            .where(media_products.c.media_id == media_id, Product.deleted_at.is_(None))
        )
    }
    removed, added = current.keys() - products.keys(), products.keys() - current.keys()
    if removed or added:
        changes |= diff({"products": _names(current)}, {"products": _names(products)})
        db.execute(
            delete(media_products).where(
                media_products.c.media_id == media_id, media_products.c.product_id.in_(removed)
            )
        )
        if added:
            db.execute(
                insert(media_products), [{"media_id": media_id, "product_id": p} for p in added]
            )
    if changes:
        for field, value in values.items():
            setattr(media, field, value)
        media.search_text = _search_text(values)
        if changes.keys() & RIGHTS_FIELDS:
            media.rights_confirmed_at = datetime.now(UTC)
        _record(db, actor, media, Action.UPDATED, current.keys() | products.keys(), changes)
    db.commit()
    return get_media(db, media_id)


def fill_details(db: Session, media: MediaAsset) -> None:
    """Mede áudio e vídeo enviados antes da Etapa 4. Se o arquivo não abre, fica como está."""
    if media.kind == "image" or media.duration_ms is not None:
        return
    try:
        details = inspect_audio_video(media.content, media.kind, media.content_type)
    except FfmpegError:
        return
    media.duration_ms = details.duration_ms
    media.width, media.height = details.width, details.height
    media.thumbnail = details.thumbnail


def add_proof(db: Session, actor: AdminUser, media_id: uuid.UUID, raw: bytes) -> MediaAsset:
    content, content_type = process_proof(raw)
    media = _lock_media(db, media_id)
    if media.deleted_at is not None:
        raise NotFoundError("Mídia não encontrada.")
    db.add(
        LicenseProof(
            media_id=media_id,
            content_type=content_type,
            size_bytes=len(content),
            content=content,
            created_at=datetime.now(UTC),
        )
    )
    changes = {"license_proof": {"from": None, "to": "enviado"}}
    _record(db, actor, media, Action.UPDATED, _linked_ids(db, media_id), changes)
    db.commit()
    return get_media(db, media_id)


def read_proof(db: Session, media_id: uuid.UUID) -> tuple[bytes, str]:
    """O comprovante mais recente. Continua acessível com a mídia excluída."""
    row = db.execute(
        select(LicenseProof.content, LicenseProof.content_type)
        .where(LicenseProof.media_id == media_id)
        .order_by(LicenseProof.created_at.desc())
        .limit(1)
    ).first()
    if row is None:
        raise NotFoundError("Comprovante não encontrado.")
    return row.content, row.content_type


def delete_media(db: Session, actor: AdminUser, media_id: uuid.UUID) -> None:
    media = _lock_media(db, media_id)
    if media.deleted_at is not None:
        raise NotFoundError("Mídia não encontrada.")
    media.deleted_at = datetime.now(UTC)
    _record(db, actor, media, Action.DELETED, _linked_ids(db, media_id))
    db.commit()


def restore_media(db: Session, actor: AdminUser, media_id: uuid.UUID) -> MediaAsset:
    media = _lock_media(db, media_id)
    if media.deleted_at is None:
        raise ConflictError("A mídia não está excluída.")
    media.deleted_at = None
    _record(db, actor, media, Action.RESTORED, _linked_ids(db, media_id))
    db.commit()
    return get_media(db, media_id)
