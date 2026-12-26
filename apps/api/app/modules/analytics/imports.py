"""Importação em duas etapas: a prévia só lê; a confirmação grava tudo ou nada."""

import hashlib
import json
import uuid
from collections import Counter, defaultdict
from datetime import UTC, datetime
from decimal import Decimal

from pydantic import ValidationError
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.core.csv_table import CellError, parse_date, parse_money
from app.core.database import commit_or_conflict
from app.core.errors import ConflictError, FieldError, NotFoundError
from app.core.types import fold
from app.modules.analytics import csv_format as fmt
from app.modules.analytics.models import MetricEntry, MetricImport
from app.modules.analytics.schemas import (
    METRICS,
    EntryValues,
    ImportPreview,
    ImportRow,
    RowStatus,
    Totals,
)
from app.modules.analytics.service import (
    columns,
    entry_key,
    numbers,
    reference_error,
    warnings_for,
)
from app.modules.auth.models import AdminUser
from app.modules.history.service import Action, EntityType, record
from app.modules.products.models import Product
from app.modules.video.models import Video

COUNTS = {"views": "visualizacoes", "clicks": "cliques", "sales": "vendas"}
LABELS = {
    "occurred_on": "Data",
    "views": "Visualizações",
    "clicks": "Cliques",
    "sales": "Vendas",
    "commission": "Comissão",
    "evidence": "Evidência",
}
CHANGED = "Os dados mudaram desde a prévia. Nada foi gravado: confira a prévia de novo."


class _Catalog:
    """Produtos e vídeos ativos. Só aceita correspondência exata: não adivinha."""

    def __init__(self, db: Session) -> None:
        self.products = {
            item.id: item
            for item in db.scalars(select(Product).where(Product.deleted_at.is_(None)))
        }
        self.videos = {
            item.id: item
            for item in db.scalars(select(Video).where(Video.deleted_at.is_(None)))
            if item.product_id in self.products
        }
        self.by_name: dict[str, list[Product]] = defaultdict(list)
        self.by_title: dict[str, list[Video]] = defaultdict(list)
        for product in self.products.values():
            self.by_name[_same(product.name)].append(product)
        for video in self.videos.values():
            self.by_title[_same(video.title)].append(video)

    def product(self, code: str, name: str) -> Product | None:
        return _pick("Produto", "codigo_produto", self.products, self.by_name, code, name)

    def video(self, code: str, title: str, product: Product | None) -> Video | None:
        by_title = self.by_title
        if product:
            # Títulos iguais em produtos diferentes são comuns; o produto desfaz a dúvida.
            same = [v for v in by_title.get(_same(title), []) if v.product_id == product.id]
            by_title = {_same(title): same} if same else by_title
        return _pick("Vídeo", "codigo_video", self.videos, by_title, code, title)


def _same(text: str) -> str:
    return " ".join(fold(text).split())


def _pick[T](label: str, column: str, by_id: dict, by_text: dict, code: str, text: str) -> T | None:
    if code:
        try:
            found = by_id.get(uuid.UUID(code))
        except ValueError:
            found = None
        if found is None:
            raise CellError(f"{label}: o código não foi encontrado.")
        return found
    if not text:
        return None
    options = by_text.get(_same(text), [])
    if not options:
        raise CellError(f"{label}: “{text[:80]}” não está no cadastro.")
    if len(options) > 1:
        raise CellError(f"{label}: há {len(options)} com este nome. Preencha {column}.")
    return options[0]


def _evaluate(line: int, cells: dict[str, str], catalog: _Catalog) -> ImportRow:
    """Lê uma linha e junta todos os erros, para corrigir o arquivo de uma vez."""
    errors: list[str] = []

    def attempt(parse, *args):
        try:
            return parse(*args)
        except CellError as exc:
            errors.append(str(exc))
            return None

    shape = cells.pop("_shape", None)
    row = ImportRow(line=line, status=RowStatus.ERROR, messages=[], cells=cells)
    if shape:
        row.messages = [shape]
        return row

    def cell(name: str) -> str:
        return cells.get(name, "")

    product = attempt(catalog.product, cell("codigo_produto"), cell("produto"))
    video = attempt(catalog.video, cell("codigo_video"), cell("video"), product)
    named_product = bool(cell("codigo_produto") or cell("produto"))
    if video and not named_product:
        product = catalog.products[video.product_id]
    values = {
        "occurred_on": attempt(parse_date, cell("data")),
        "source": attempt(fmt.parse_source, cell("origem")),
        "product_id": product.id if product else None,
        "video_id": video.id if video else None,
        "commission": attempt(parse_money, LABELS["commission"], cell("comissao")),
        "evidence": cell("evidencia") or None,
    }
    for field, name in COUNTS.items():
        values[field] = attempt(fmt.parse_count, LABELS[field], cell(name))
    if errors:
        row.messages = errors
        return row
    try:
        checked = EntryValues(**values)
    except ValidationError as exc:
        row.messages = [_explain(error) for error in exc.errors()]
        return row
    if error := reference_error(checked, product, video):
        row.messages = [error[1]]
        return row
    row.values = checked
    row.product_name = product.name if product else None
    row.video_title = video.title if video else None
    row.warnings = warnings_for(checked)
    row.status = RowStatus.NEW
    return row


def _explain(error: dict) -> str:
    message = error["msg"].removeprefix("Value error, ")
    if error["type"] in ("less_than_equal", "string_too_long"):
        message = "Valor grande demais." if error["type"] == "less_than_equal" else "Texto longo."
    field = next((LABELS[part] for part in error["loc"] if part in LABELS), None)
    return f"{field}: {message}" if field else message


def _mark_repeated(db: Session, rows: list[ImportRow]) -> None:
    valid = [row for row in rows if row.values]
    if not valid:
        return
    dates = [row.values.occurred_on for row in valid]
    saved: dict[tuple, tuple[str, tuple]] = {}
    # Mesmo dia, origem, produto e vídeo, com qualquer evidência.
    days: dict[tuple, set[tuple]] = defaultdict(set)
    for entry in db.scalars(
        select(MetricEntry).where(
            MetricEntry.deleted_at.is_(None),
            MetricEntry.occurred_on.between(min(dates), max(dates)),
        )
    ):
        key = entry_key(entry)
        saved[key] = ("um registro já gravado", numbers(entry))
        days[key[:-1]].add(numbers(entry))
    for row in valid:
        key, current = entry_key(row.values), numbers(row.values)
        if key in saved:
            where, existing = saved[key]
            if existing == current:
                row.status, row.messages = RowStatus.DUPLICATE, [f"Igual a {where}."]
            else:
                row.status = RowStatus.CONFLICT
                row.messages = [
                    f"Tem a mesma data, origem, produto, vídeo e evidência que {where},"
                    " mas outros números. Corrija um dos dois."
                ]
            continue
        if current in days[key[:-1]]:
            row.warnings.append("Mesmos números de outro registro do dia. Confira a evidência.")
        saved[key] = (f"a linha {row.line}", current)
        days[key[:-1]].add(current)


def _digest(raw: bytes, rows: list[ImportRow]) -> str:
    seen = [
        [
            row.line,
            row.status,
            row.messages,
            row.warnings,
            row.values and row.values.model_dump_json(),
            row.product_name,
            row.video_title,
        ]
        for row in rows
    ]
    return hashlib.sha256(raw + json.dumps(seen).encode()).hexdigest()


def _sum(rows: list[ImportRow]) -> Totals:
    new = [row.values for row in rows if row.status is RowStatus.NEW]
    sums = {}
    for metric in METRICS:
        informed = [value for v in new if (value := getattr(v, metric)) is not None]
        sums[metric] = (
            sum(informed, Decimal(0) if metric == "commission" else 0) if informed else None
        )
    return Totals(records=len(new), **sums)


def preview(db: Session, filename: str, raw: bytes) -> ImportPreview:
    """Não grava nada."""
    table = fmt.read_csv(raw)
    catalog = _Catalog(db)
    rows = [_evaluate(line, cells, catalog) for line, cells in table.rows]
    _mark_repeated(db, rows)
    counts = Counter(row.status for row in rows)
    return ImportPreview(
        filename=filename,
        digest=_digest(raw, rows),
        counts={status: counts[status] for status in RowStatus},
        ignored_columns=table.ignored_columns,
        already_imported_at=db.scalar(
            select(func.max(MetricImport.created_at)).where(
                MetricImport.sha256 == hashlib.sha256(raw).hexdigest(),
                MetricImport.undone_at.is_(None),
            )
        ),
        totals=_sum(rows),
        rows=rows,
    )


def confirm(
    db: Session, actor: AdminUser, filename: str, raw: bytes, digest: str, accept_partial: bool
) -> MetricImport:
    """Refaz a leitura e só grava se o resultado for idêntico ao que a pessoa viu."""
    checked = preview(db, filename, raw)
    if checked.digest != digest:
        raise ConflictError(CHANGED)
    new = [row for row in checked.rows if row.status is RowStatus.NEW]
    if not new:
        raise ConflictError("Nenhuma linha nova para gravar.")
    skipped = len(checked.rows) - len(new)
    if skipped and not accept_partial:
        raise FieldError("accept_partial", "Confirme que algumas linhas ficarão de fora.")
    done = MetricImport(
        id=uuid.uuid4(),
        filename=filename,
        sha256=hashlib.sha256(raw).hexdigest(),
        created_count=len(new),
        skipped_count=skipped,
    )
    db.add(done)
    db.flush()
    db.add_all(
        MetricEntry(id=uuid.uuid4(), import_id=done.id, **columns(row.values)) for row in new
    )
    changes = {"records": {"from": None, "to": str(len(new))}}
    record(db, actor, EntityType.METRIC_IMPORT, done.id, filename, Action.CREATED, changes=changes)
    commit_or_conflict(db, {"uq_metric_entries_active": CHANGED})
    db.refresh(done)
    return done


def list_imports(db: Session, page: int, page_size: int) -> tuple[list[MetricImport], int]:
    total = db.scalar(select(func.count()).select_from(MetricImport))
    rows = db.scalars(
        select(MetricImport)
        .order_by(MetricImport.created_at.desc(), MetricImport.id)
        .limit(page_size)
        .offset((page - 1) * page_size)
    )
    return list(rows), total


def undo(db: Session, actor: AdminUser, import_id: uuid.UUID) -> MetricImport:
    """Exclui os registros da importação, inclusive os editados depois. Cada um é restaurável."""
    done = db.scalar(select(MetricImport).where(MetricImport.id == import_id).with_for_update())
    if done is None:
        raise NotFoundError("Importação não encontrada.")
    if done.undone_at is not None:
        raise ConflictError("Esta importação já foi desfeita.")
    now = datetime.now(UTC)
    removed = db.execute(
        update(MetricEntry)
        .where(MetricEntry.import_id == import_id, MetricEntry.deleted_at.is_(None))
        .values(deleted_at=now)
    )
    done.undone_at = now
    changes = {"records": {"from": str(removed.rowcount), "to": "0"}}
    record(
        db, actor, EntityType.METRIC_IMPORT, done.id, done.filename, Action.DELETED, changes=changes
    )
    db.commit()
    return done
