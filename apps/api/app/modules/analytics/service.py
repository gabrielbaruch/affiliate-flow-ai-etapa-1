import uuid
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy import ColumnElement, Select, func, select
from sqlalchemy.orm import Session, selectinload

from app.core.database import commit_or_conflict
from app.core.errors import ConflictError, FieldError, NotFoundError
from app.core.types import fold
from app.modules.analytics.models import MetricEntry
from app.modules.analytics.schemas import (
    METRICS,
    SOURCE_LABELS,
    Bucket,
    EntryInput,
    EntryValues,
    Group,
    Options,
    Rate,
    Source,
    SourceTotals,
    Summary,
    Totals,
)
from app.modules.auth.models import AdminUser
from app.modules.content.brief import PLATFORM_NAMES
from app.modules.history.service import Action, EntityType, diff, record
from app.modules.platforms.rules import Platform
from app.modules.products.models import Product
from app.modules.video.models import Video

DUPLICATE = (
    "Já existe um registro com a mesma data, origem, produto, vídeo e evidência."
    " Edite o existente ou diferencie a evidência, por exemplo com o número do pedido."
)
CONFLICTS = {"uq_metric_entries_active": DUPLICATE}


@dataclass(frozen=True)
class Filters:
    start: date | None = None
    end: date | None = None
    product_id: uuid.UUID | None = None
    video_id: uuid.UUID | None = None
    source: Source | None = None
    # Loja do produto. Registros sem produto ficam de fora deste filtro.
    platform: Platform | None = None

    def conditions(self) -> list[ColumnElement[bool]]:
        if self.start and self.end and self.start > self.end:
            raise FieldError("start", "O início do período é depois do fim.")
        found = []
        if self.start:
            found.append(MetricEntry.occurred_on >= self.start)
        if self.end:
            found.append(MetricEntry.occurred_on <= self.end)
        if self.product_id:
            found.append(MetricEntry.product_id == self.product_id)
        if self.video_id:
            found.append(MetricEntry.video_id == self.video_id)
        if self.source:
            found.append(MetricEntry.source == self.source)
        if self.platform:
            of_store = select(Product.id).where(Product.platform == self.platform)
            found.append(MetricEntry.product_id.in_(of_store))
        return found


# --- regras de um registro, comuns ao formulário e ao CSV ---


def evidence_key(evidence: str | None) -> str:
    return " ".join(fold(evidence or "").split())


def entry_key(values: EntryValues | MetricEntry) -> tuple:
    """O que faz dois registros serem o mesmo. Igual ao índice único do banco."""
    return (
        values.occurred_on,
        str(values.source),
        values.product_id,
        values.video_id,
        evidence_key(values.evidence),
    )


def numbers(values: EntryValues | MetricEntry) -> tuple:
    return tuple(getattr(values, metric) for metric in METRICS)


def reference_error(
    values: EntryValues, product: Product | None, video: Video | None
) -> tuple[str, str] | None:
    """Campo e motivo, quando os vínculos não se sustentam."""
    if video and values.product_id != video.product_id:
        return "video_id", "O vídeo é de outro produto."
    if product and values.source in PLATFORM_NAMES and values.source != product.platform:
        return "source", (
            f"O produto é da loja {PLATFORM_NAMES[product.platform]},"
            f" mas a origem é {SOURCE_LABELS[values.source]}."
        )
    if product and not values.evidence and (values.sales or values.commission):
        return "evidence", (
            "Para ligar venda ou comissão a um produto ou vídeo, diga a evidência:"
            " relatório, número do pedido ou código do link."
        )
    return None


def warnings_for(values: EntryValues | MetricEntry) -> list[str]:
    found = []
    if None not in (values.views, values.clicks) and values.clicks > values.views:
        found.append("Há mais cliques que visualizações. Confira.")
    if None not in (values.clicks, values.sales) and values.sales > values.clicks:
        found.append("Há mais vendas que cliques. Confira.")
    if values.commission and values.sales == 0:
        found.append("Há comissão sem nenhuma venda. Confira.")
    return found


# --- leitura ---


def _with_references(query: Select) -> Select:
    return query.options(selectinload(MetricEntry.product), selectinload(MetricEntry.video))


def list_entries(
    db: Session,
    filters: Filters,
    *,
    import_id: uuid.UUID | None,
    deleted: bool,
    page: int,
    page_size: int,
) -> tuple[list[MetricEntry], int]:
    query = select(MetricEntry).where(
        MetricEntry.deleted_at.is_not(None) if deleted else MetricEntry.deleted_at.is_(None),
        *filters.conditions(),
    )
    if import_id:
        query = query.where(MetricEntry.import_id == import_id)
    total = db.scalar(select(func.count()).select_from(query.subquery()))
    rows = db.scalars(
        _with_references(query)
        .order_by(MetricEntry.occurred_on.desc(), MetricEntry.created_at.desc(), MetricEntry.id)
        .limit(page_size)
        .offset((page - 1) * page_size)
    )
    return list(rows), total


def all_entries(db: Session, filters: Filters) -> Iterable[MetricEntry]:
    """Os mesmos registros do resumo, em ordem de data, para exportar."""
    return db.scalars(
        _with_references(select(MetricEntry))
        .where(MetricEntry.deleted_at.is_(None), *filters.conditions())
        .order_by(MetricEntry.occurred_on, MetricEntry.created_at, MetricEntry.id)
    )


def get_entry(db: Session, entry_id: uuid.UUID) -> MetricEntry:
    """Devolve também registros excluídos, para consulta e restauração."""
    entry = db.scalar(
        _with_references(select(MetricEntry))
        .where(MetricEntry.id == entry_id)
        .execution_options(populate_existing=True)
    )
    if entry is None:
        raise NotFoundError("Registro não encontrado.")
    return entry


def list_options(db: Session) -> Options:
    """Produtos e vídeos que têm registros. Inclui os excluídos: os números continuam valendo."""
    active = MetricEntry.deleted_at.is_(None)
    products = db.scalars(
        select(Product)
        .where(Product.id.in_(select(MetricEntry.product_id).where(active)))
        .order_by(Product.name, Product.id)
    )
    videos = db.scalars(
        select(Video)
        .where(Video.id.in_(select(MetricEntry.video_id).where(active)))
        .order_by(Video.title, Video.id)
    )
    return Options.model_validate(
        {"products": list(products), "videos": list(videos)}, from_attributes=True
    )


# --- cálculos ---

SUMS = [func.sum(getattr(MetricEntry, metric)).label(metric) for metric in METRICS]
COUNT = func.count().label("records")


def _totals(row) -> dict:
    # A soma de inteiros volta do banco como decimal.
    whole = {m: None if (v := getattr(row, m)) is None else int(v) for m in METRICS[:3]}
    return whole | {"commission": row.commission, "records": row.records}


def _rate(part: Decimal | None, whole: Decimal | None, records: int, scale: int, places: str):
    if not records or not whole:
        return Rate(value=None, records=records)
    value = (Decimal(part) * scale / Decimal(whole)).quantize(Decimal(places), ROUND_HALF_UP)
    return Rate(value=value, records=records)


def _paired_rate(db: Session, where: list, part, whole, scale: int) -> Rate:
    """Divide só o que veio junto: visualizações de um lugar e vendas de outro não se misturam."""
    row = db.execute(
        select(func.sum(part), func.sum(whole), func.count()).where(
            *where, part.is_not(None), whole.is_not(None)
        )
    ).one()
    return _rate(*row, scale, "0.01")


def _next(start: date, grain: str) -> date:
    if grain == "day":
        return start + timedelta(days=1)
    if grain == "week":
        return start + timedelta(days=7 - start.weekday())
    if grain == "month":
        return (start.replace(day=1) + timedelta(days=32)).replace(day=1)
    return date(start.year + 1, 1, 1)


def _grain(start: date, end: date) -> str:
    days = (end - start).days + 1
    if days <= 31:
        return "day"
    if days <= 7 * 26:
        return "week"
    return "month" if days <= 366 * 3 else "year"


def _series(db: Session, where: list, filters: Filters) -> tuple[str, list[Bucket]]:
    """Soma por intervalo. Os sem registro continuam nulos, para não parecerem zero."""
    by_day = {
        row.occurred_on: _totals(row)
        for row in db.execute(
            select(MetricEntry.occurred_on, *SUMS, COUNT)
            .where(*where)
            .group_by(MetricEntry.occurred_on)
        )
    }
    if not by_day:
        return "day", []
    start, end = filters.start or min(by_day), filters.end or max(by_day)
    grain, buckets = _grain(start, end), []
    while start <= end:
        following = _next(start, grain)
        last = min(following - timedelta(days=1), end)
        days = [by_day[day] for day in by_day if start <= day <= last]
        values = {
            metric: sum(informed) if informed else None
            for metric in METRICS
            for informed in [[day[metric] for day in days if day[metric] is not None]]
        }
        buckets.append(
            Bucket(start=start, end=last, records=sum(day["records"] for day in days), **values)
        )
        start = following
    return grain, buckets


def _groups(db: Session, where: list, model, column, label) -> list[Group]:
    rows = db.execute(
        select(column.label("id"), label.label("label"), model.deleted_at, *SUMS, COUNT)
        .select_from(MetricEntry)
        .outerjoin(model, model.id == column)
        .where(*where)
        .group_by(column, label, model.deleted_at)
        .order_by(label.nulls_last(), column)
    )
    return [
        Group(id=row.id, label=row.label, deleted=row.deleted_at is not None, **_totals(row))
        for row in rows
    ]


def summarize(db: Session, filters: Filters) -> Summary:
    where = [MetricEntry.deleted_at.is_(None), *filters.conditions()]
    totals = db.execute(select(*SUMS, COUNT).where(*where)).one()
    by_source = db.execute(
        select(MetricEntry.source, *SUMS, COUNT)
        .where(*where)
        .group_by(MetricEntry.source)
        .order_by(MetricEntry.source)
    )
    grain, series = _series(db, where, filters)
    return Summary(
        totals=Totals(**_totals(totals)),
        click_rate=_paired_rate(db, where, MetricEntry.clicks, MetricEntry.views, 100),
        sale_rate=_paired_rate(db, where, MetricEntry.sales, MetricEntry.clicks, 100),
        commission_per_sale=_paired_rate(db, where, MetricEntry.commission, MetricEntry.sales, 1),
        grain=grain,
        series=series,
        by_product=_groups(db, where, Product, MetricEntry.product_id, Product.name),
        by_video=_groups(db, where, Video, MetricEntry.video_id, Video.title),
        by_source=[SourceTotals(source=row.source, **_totals(row)) for row in by_source],
    )


# --- escrita ---


def _resolve(
    db: Session, data: EntryInput, current: MetricEntry | None
) -> tuple[EntryValues, Product | None, Video | None]:
    """Confere os vínculos. Um produto excluído só é aceito se o registro já era dele."""

    def usable(item: Product | Video | None, kept: uuid.UUID | None) -> bool:
        return item is not None and (item.deleted_at is None or item.id == kept)

    video = db.get(Video, data.video_id) if data.video_id else None
    if data.video_id and not usable(video, current and current.video_id):
        raise FieldError("video_id", "Vídeo não encontrado.")
    # O produto do vídeo é um fato do cadastro, então pode ser preenchido.
    product_id = data.product_id or (video.product_id if video else None)
    product = db.get(Product, product_id) if product_id else None
    if product_id and not usable(product, current and current.product_id):
        raise FieldError("product_id", "Produto não encontrado.")
    values = EntryValues(
        **data.model_dump(exclude={"similar_confirmed", "product_id", "evidence"}),
        product_id=product_id,
        evidence=data.evidence or None,
    )
    if error := reference_error(values, product, video):
        raise FieldError(*error)
    return values, product, video


def _check_similar(db: Session, values: EntryValues, ignore: uuid.UUID | None) -> None:
    same_day = db.scalars(
        select(MetricEntry).where(
            MetricEntry.deleted_at.is_(None),
            MetricEntry.occurred_on == values.occurred_on,
            MetricEntry.source == values.source,
            MetricEntry.product_id.is_not_distinct_from(values.product_id),
            MetricEntry.video_id.is_not_distinct_from(values.video_id),
        )
    )
    for other in same_day:
        if other.id == ignore:
            continue
        if entry_key(other) == entry_key(values):
            raise ConflictError(DUPLICATE)
        if numbers(other) == numbers(values):
            raise FieldError(
                "similar_confirmed",
                "Já há um registro com os mesmos números nesse dia, com outra evidência."
                " Confirme que não é o mesmo.",
            )


def _logged(values: EntryValues | MetricEntry, product: Product | None, video: Video | None):
    return {
        "occurred_on": values.occurred_on.isoformat(),
        "source": str(values.source),
        "product": product.name if product else None,
        "video": video.title if video else None,
        **{m: None if (v := getattr(values, m)) is None else str(v) for m in METRICS},
        "evidence": values.evidence,
    }


def _record(db: Session, actor: AdminUser, entry: MetricEntry, action: Action, changes=None):
    label = f"{entry.occurred_on:%d/%m/%Y}, {SOURCE_LABELS[Source(entry.source)]}"
    record(
        db,
        actor,
        EntityType.METRIC,
        entry.id,
        label,
        action,
        product_id=entry.product_id,
        changes=changes,
    )


def columns(values: EntryValues) -> dict:
    return values.model_dump() | {
        "source": values.source.value,
        "evidence_key": evidence_key(values.evidence),
    }


def create_entry(db: Session, actor: AdminUser, data: EntryInput) -> uuid.UUID:
    values, product, video = _resolve(db, data, None)
    if not data.similar_confirmed:
        _check_similar(db, values, None)
    entry = MetricEntry(id=uuid.uuid4(), **columns(values))
    db.add(entry)
    _record(db, actor, entry, Action.CREATED, diff({}, _logged(values, product, video)))
    commit_or_conflict(db, CONFLICTS)
    return entry.id


def _lock(db: Session, entry_id: uuid.UUID) -> MetricEntry:
    entry = db.scalar(select(MetricEntry).where(MetricEntry.id == entry_id).with_for_update())
    if entry is None:
        raise NotFoundError("Registro não encontrado.")
    return entry


def update_entry(db: Session, actor: AdminUser, entry_id: uuid.UUID, data: EntryInput) -> None:
    entry = _lock(db, entry_id)
    if entry.deleted_at is not None:
        raise NotFoundError("Registro não encontrado.")
    values, product, video = _resolve(db, data, entry)
    if not data.similar_confirmed:
        _check_similar(db, values, entry.id)
    old_product = db.get(Product, entry.product_id) if entry.product_id else None
    old_video = db.get(Video, entry.video_id) if entry.video_id else None
    changes = diff(_logged(entry, old_product, old_video), _logged(values, product, video))
    if changes:
        for field, value in columns(values).items():
            setattr(entry, field, value)
        _record(db, actor, entry, Action.UPDATED, changes)
    commit_or_conflict(db, CONFLICTS)


def delete_entry(db: Session, actor: AdminUser, entry_id: uuid.UUID) -> None:
    entry = _lock(db, entry_id)
    if entry.deleted_at is not None:
        raise NotFoundError("Registro não encontrado.")
    entry.deleted_at = datetime.now(UTC)
    _record(db, actor, entry, Action.DELETED)
    db.commit()


def restore_entry(db: Session, actor: AdminUser, entry_id: uuid.UUID) -> None:
    entry = _lock(db, entry_id)
    if entry.deleted_at is None:
        raise ConflictError("O registro não está excluído.")
    entry.deleted_at = None
    _record(db, actor, entry, Action.RESTORED)
    commit_or_conflict(db, CONFLICTS)
