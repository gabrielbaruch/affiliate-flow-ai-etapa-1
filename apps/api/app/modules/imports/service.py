"""Importação de endereços: prévia, fila de preenchimento e cadastro.

A prévia só lê. A confirmação grava na fila. Cada item vira produto quando nome e preço
estão preenchidos, ou vira link de um produto que já existe.
"""

import hashlib
import uuid
from collections import Counter
from collections.abc import Callable
from datetime import UTC, date, datetime, time

from sqlalchemy import ColumnElement, and_, func, or_, select, update
from sqlalchemy.orm import Session, selectinload

from app.core.clock import BRASILIA
from app.core.csv_table import Table, write_table
from app.core.database import commit_or_conflict, flush_or_conflict
from app.core.errors import ConflictError, FieldError, NotFoundError
from app.modules.affiliate_links import service as links
from app.modules.affiliate_links.schemas import AffiliateLinkCreate
from app.modules.auth.models import AdminUser
from app.modules.history.service import Action, EntityType, record
from app.modules.imports.models import ImportBatch, ImportItem
from app.modules.imports.reader import COLUMNS, LABELS, evaluate, pending_of
from app.modules.imports.schemas import (
    ImportPreview,
    ItemComplete,
    ItemFailure,
    ItemOut,
    ItemStatus,
    ItemUpdate,
    PreviewRow,
    ReadyResult,
    RowStatus,
)
from app.modules.platforms.rules import (
    InvalidUrlError,
    Platform,
    product_external_id,
    validate_affiliate_url,
)
from app.modules.products import service as products
from app.modules.products.models import Product
from app.modules.products.schemas import FieldSource, ProductCreate

CHANGED = "Os dados mudaram desde a prévia. Nada foi gravado: confira a prévia de novo."
QUEUE_CONFLICTS = {
    "uq_import_items_external_id_pending": "Este anúncio já está na fila de importação.",
    "uq_import_items_affiliate_url_pending": "Este link já está na fila de importação.",
}
RELATED = (selectinload(ImportItem.product), selectinload(ImportItem.category))
# Quantos itens prontos viram produto em uma chamada.
READY_LIMIT = 200


def _ready_condition() -> ColumnElement[bool]:
    return and_(
        ImportItem.status == ItemStatus.PENDING,
        or_(
            and_(ImportItem.product_id.is_not(None), ImportItem.affiliate_url.is_not(None)),
            and_(
                ImportItem.product_url.is_not(None),
                ImportItem.name.is_not(None),
                ImportItem.price.is_not(None),
            ),
        ),
    )


def item_out(item: ImportItem) -> ItemOut:
    pending = [] if item.product_id else pending_of(item)
    required = {"name", "price", "product_url"}
    ready = item.status == ItemStatus.PENDING and not required & set(pending)
    fields = {f: getattr(item, f) for f in ItemOut.model_fields if f not in ("pending", "ready")}
    return ItemOut.model_validate(
        fields | {"pending": pending, "ready": ready}, from_attributes=True
    )


# --- importação ---


def template() -> str:
    """Só o cabeçalho, para não misturar exemplo com dado real."""
    return write_table(COLUMNS, [])


def preview(db: Session, label: str, raw: bytes, read: Callable[[], Table]) -> ImportPreview:
    """Não grava nada."""
    table = read()
    rows = evaluate(db, table)
    counts = Counter(row.status for row in rows)
    seen = "\n".join(row.model_dump_json() for row in rows)
    return ImportPreview(
        label=label,
        digest=hashlib.sha256(raw + seen.encode()).hexdigest(),
        counts={status: counts[status] for status in RowStatus},
        ignored_columns=table.ignored_columns,
        rows=rows,
    )


def _checked_at(day: date | None, now: datetime) -> datetime:
    """Meio-dia em Brasília: a pessoa informou só o dia."""
    if day is None:
        return now
    return min(now, datetime.combine(day, time(12), BRASILIA))


def _item(batch: ImportBatch, row: PreviewRow, now: datetime) -> ImportItem:
    values = row.values.model_dump()
    check = products.new_check(FieldSource.CSV, _checked_at(row.checked_on, now))
    return ImportItem(
        id=uuid.uuid4(),
        batch_id=batch.id,
        line=row.line,
        status=ItemStatus.PENDING,
        platform=row.platform,
        product_url=row.product_url,
        external_id=row.external_id,
        affiliate_url=row.affiliate_url,
        product_id=row.product_id,
        field_checks={
            field: check
            for field, column in products.CHECKED_FIELDS.items()
            if values[column] is not None
        },
        **values,
    )


def confirm(
    db: Session,
    actor: AdminUser,
    source: str,
    checked: ImportPreview,
    digest: str,
    accept_partial: bool,
) -> ImportBatch:
    """Só grava se a leitura de agora for idêntica à que a pessoa viu."""
    if checked.digest != digest:
        raise ConflictError(CHANGED)
    new = [row for row in checked.rows if row.status is RowStatus.NEW]
    if not new:
        raise ConflictError("Nenhum endereço novo para importar.")
    skipped = len(checked.rows) - len(new)
    if skipped and not accept_partial:
        raise FieldError("accept_partial", "Confirme que algumas linhas ficarão de fora.")
    batch = ImportBatch(
        id=uuid.uuid4(),
        source=source,
        label=checked.label,
        created_count=len(new),
        skipped_count=skipped,
    )
    db.add(batch)
    db.flush()
    now = datetime.now(UTC)
    db.add_all(_item(batch, row, now) for row in new)
    record(
        db,
        actor,
        EntityType.PRODUCT_IMPORT,
        batch.id,
        batch.label,
        Action.CREATED,
        changes={"records": {"from": None, "to": str(len(new))}},
    )
    commit_or_conflict(db, dict.fromkeys(QUEUE_CONFLICTS, CHANGED))
    db.refresh(batch)
    return batch


def list_batches(db: Session, page: int, page_size: int) -> tuple[list[ImportBatch], int]:
    total = db.scalar(select(func.count()).select_from(ImportBatch))
    rows = db.scalars(
        select(ImportBatch)
        .order_by(ImportBatch.created_at.desc(), ImportBatch.id)
        .limit(page_size)
        .offset((page - 1) * page_size)
    )
    return list(rows), total


def undo(db: Session, actor: AdminUser, batch_id: uuid.UUID) -> ImportBatch:
    """Descarta o que ainda está na fila. O que já virou produto continua cadastrado."""
    batch = db.scalar(select(ImportBatch).where(ImportBatch.id == batch_id).with_for_update())
    if batch is None:
        raise NotFoundError("Importação não encontrada.")
    if batch.undone_at is not None:
        raise ConflictError("Esta importação já foi desfeita.")
    removed = db.execute(
        update(ImportItem)
        .where(ImportItem.batch_id == batch_id, ImportItem.status == ItemStatus.PENDING)
        .values(status=ItemStatus.DISCARDED)
    )
    batch.undone_at = datetime.now(UTC)
    record(
        db,
        actor,
        EntityType.PRODUCT_IMPORT,
        batch.id,
        batch.label,
        Action.DELETED,
        changes={"records": {"from": str(removed.rowcount), "to": "0"}},
    )
    db.commit()
    return batch


# --- fila ---


def list_items(
    db: Session,
    *,
    status: ItemStatus | None,
    batch_id: uuid.UUID | None,
    ready: bool,
    page: int,
    page_size: int,
) -> tuple[list[ImportItem], int]:
    query = select(ImportItem).join(ImportItem.batch)
    if status:
        query = query.where(ImportItem.status == status)
    if batch_id:
        query = query.where(ImportItem.batch_id == batch_id)
    if ready:
        query = query.where(_ready_condition())
    total = db.scalar(
        select(func.count()).select_from(query.with_only_columns(ImportItem.id).subquery())
    )
    rows = db.scalars(
        query.options(*RELATED)
        .order_by(ImportBatch.created_at.desc(), ImportItem.line, ImportItem.id)
        .limit(page_size)
        .offset((page - 1) * page_size)
    )
    return list(rows), total


def get_item(db: Session, item_id: uuid.UUID) -> ImportItem:
    item = db.scalar(
        select(ImportItem)
        .where(ImportItem.id == item_id)
        .options(*RELATED)
        .execution_options(populate_existing=True)
    )
    if item is None:
        raise NotFoundError("Item não encontrado.")
    return item


def _lock_item(db: Session, item_id: uuid.UUID, status: ItemStatus) -> ImportItem:
    item = db.scalar(
        select(ImportItem)
        .where(ImportItem.id == item_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if item is None:
        raise NotFoundError("Item não encontrado.")
    if item.status != status:
        raise ConflictError("A situação deste item mudou. Recarregue a página.")
    return item


def update_item(db: Session, item_id: uuid.UUID, data: ItemUpdate) -> ImportItem:
    item = _lock_item(db, item_id, ItemStatus.PENDING)
    # Texto apagado no formulário volta a ser pendente.
    values = {k: None if v == "" else v for k, v in data.model_dump(exclude_unset=True).items()}
    if not (values.get("product_url", item.product_url)) and not (
        values.get("affiliate_url", item.affiliate_url)
    ):
        raise FieldError("product_url", "Informe a URL original ou o link de afiliado.")
    try:
        if values.get("product_url"):
            field = "product_url"
            item.external_id = product_external_id(Platform(item.platform), values[field])
        elif "product_url" in values:
            item.external_id = None
        if values.get("affiliate_url"):
            field = "affiliate_url"
            validate_affiliate_url(Platform(item.platform), values[field])
    except InvalidUrlError as exc:
        raise FieldError(field, str(exc)) from exc
    if values.get("category_id"):
        products.active_category_name(db, values["category_id"])

    checks = dict(item.field_checks)
    manual = products.new_check(FieldSource.MANUAL, datetime.now(UTC))
    for field, column in products.CHECKED_FIELDS.items():
        if column in values and values[column] != getattr(item, column):
            checks.pop(field, None)
            if values[column] is not None:
                checks[field] = manual
    for field, value in values.items():
        setattr(item, field, value)
    item.field_checks = checks
    commit_or_conflict(db, QUEUE_CONFLICTS)
    return get_item(db, item_id)


def discard_item(db: Session, item_id: uuid.UUID) -> ImportItem:
    item = _lock_item(db, item_id, ItemStatus.PENDING)
    item.status = ItemStatus.DISCARDED
    db.commit()
    return get_item(db, item_id)


def reopen_item(db: Session, item_id: uuid.UUID) -> ImportItem:
    item = _lock_item(db, item_id, ItemStatus.DISCARDED)
    item.status = ItemStatus.PENDING
    commit_or_conflict(db, QUEUE_CONFLICTS)
    return get_item(db, item_id)


# --- cadastro ---


def _new_product(db: Session, actor: AdminUser, item: ImportItem) -> Product:
    missing = [
        LABELS[field] for field in ("product_url", "name", "price") if getattr(item, field) is None
    ]
    if missing:
        raise FieldError(
            "missing", f"Pendente de preenchimento: {', '.join(missing)}. Preencha para cadastrar."
        )
    copied = ("platform", "product_url", *products.CHECKED_FIELDS.values())
    data = ProductCreate(**{column: getattr(item, column) for column in copied})
    return products.add_product(db, actor, data, item.field_checks)


def complete_item(
    db: Session, actor: AdminUser, item_id: uuid.UUID, data: ItemComplete
) -> ImportItem:
    """Cria o produto e o link juntos, ou nenhum dos dois."""
    item = _lock_item(db, item_id, ItemStatus.PENDING)
    if item.affiliate_url and not data.official_confirmed:
        raise FieldError(
            "official_confirmed", "Confirme que o link foi gerado no programa oficial."
        )
    if data.product_id and item.product_url:
        raise FieldError("product_id", "Este item já tem a página do anúncio e vira outro produto.")
    target = data.product_id or item.product_id
    if target:
        if not item.affiliate_url:
            raise FieldError("affiliate_url", "Informe o link de afiliado.")
        product = products.get_active_product(db, target, lock=True)
        if product.platform != item.platform:
            raise FieldError("product_id", "O produto é de outra plataforma.")
    else:
        product = _new_product(db, actor, item)
    if item.affiliate_url:
        link = AffiliateLinkCreate(url=item.affiliate_url, official_confirmed=True)
        links.add_link(db, actor, product, link)
    flush_or_conflict(db, links.CONFLICTS)
    item.product_id = product.id
    item.status = ItemStatus.COMPLETED
    db.commit()
    return get_item(db, item_id)


def complete_ready(db: Session, actor: AdminUser, official_confirmed: bool) -> ReadyResult:
    """Cadastra os prontos, um por um: um item com problema não impede os outros."""
    query = select(ImportItem.id, ImportItem.name, ImportItem.affiliate_url).where(
        _ready_condition()
    )
    if not official_confirmed:
        query = query.where(ImportItem.affiliate_url.is_(None))
    found = db.execute(query.order_by(ImportItem.created_at, ImportItem.line, ImportItem.id)).all()
    failures = []
    data = ItemComplete(official_confirmed=official_confirmed)
    # Quem já falhou não trava a fila: cada chamada percorre até o limite de cadastros.
    done = tried = 0
    for item_id, name, affiliate_url in found:
        if done == READY_LIMIT:
            break
        tried += 1
        try:
            complete_item(db, actor, item_id, data)
            done += 1
        except (FieldError, ConflictError, NotFoundError) as exc:
            db.rollback()
            label = name or affiliate_url
            failures.append(ItemFailure(id=item_id, label=label, message=str(exc)))
    return ReadyResult(completed=done, failures=failures, remaining=len(found) - tried)
