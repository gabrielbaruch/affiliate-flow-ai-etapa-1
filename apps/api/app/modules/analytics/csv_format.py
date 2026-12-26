"""Formato do CSV: o mesmo na exportação e na importação.

Só lê e escreve texto. As regras de negócio ficam em service.py e imports.py.
"""

import re
from collections.abc import Iterable

from app.core.csv_table import CellError, Table, check_row_count, read_table, safe_text, write_table
from app.core.errors import FieldError
from app.core.types import fold
from app.modules.analytics.models import MetricEntry
from app.modules.analytics.schemas import SOURCE_LABELS, Source

MAX_ROWS = 5000
COLUMNS = (
    "data",
    "origem",
    "produto",
    "codigo_produto",
    "video",
    "codigo_video",
    "visualizacoes",
    "cliques",
    "vendas",
    "comissao",
    "evidencia",
)
NUMBER_COLUMNS = {"visualizacoes", "cliques", "vendas", "comissao"}
SOURCES = {fold(label): source for source, label in SOURCE_LABELS.items()} | {
    source.value: source for source in Source
}


def _cells(entry: MetricEntry) -> list[str]:
    def number(value: int | None) -> str:
        return "" if value is None else str(value)

    return [
        f"{entry.occurred_on:%d/%m/%Y}",
        SOURCE_LABELS[Source(entry.source)],
        safe_text(entry.product.name) if entry.product else "",
        str(entry.product_id or ""),
        safe_text(entry.video.title) if entry.video else "",
        str(entry.video_id or ""),
        number(entry.views),
        number(entry.clicks),
        number(entry.sales),
        "" if entry.commission is None else f"{entry.commission:.2f}".replace(".", ","),
        safe_text(entry.evidence or ""),
    ]


def write_csv(entries: Iterable[MetricEntry]) -> str:
    return write_table(COLUMNS, (_cells(entry) for entry in entries))


def read_csv(raw: bytes) -> Table:
    known, table = read_table(raw, COLUMNS)
    missing = [name for name in ("data", "origem") if name not in known]
    if missing or not NUMBER_COLUMNS & known:
        missing = missing or ["visualizacoes, cliques, vendas ou comissao"]
        raise FieldError("file", f"Faltam colunas no cabeçalho: {', '.join(missing)}.")
    check_row_count(table, MAX_ROWS)
    return table


def parse_source(text: str) -> Source:
    source = SOURCES.get(" ".join(fold(text).split()))
    if source is None:
        raise CellError(f"Origem: use {', '.join(SOURCE_LABELS.values())}.")
    return source


def parse_count(label: str, text: str) -> int | None:
    if not text:
        return None
    if re.fullmatch(r"\d{1,3}(\.\d{3})+", text):
        text = text.replace(".", "")
    if not re.fullmatch(r"[0-9]{1,13}", text):
        raise CellError(f"{label}: “{text[:20]}” não é um número inteiro.")
    return int(text)
