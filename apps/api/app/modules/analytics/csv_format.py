"""Formato do CSV: o mesmo na exportação e na importação.

Só lê e escreve texto. As regras de negócio ficam em service.py e imports.py.
"""

import csv
import io
import re
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from app.core.errors import FieldError
from app.core.types import fold
from app.modules.analytics.models import MetricEntry
from app.modules.analytics.schemas import SOURCE_LABELS, Source

MAX_FILE_BYTES = 1024 * 1024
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
# Uma planilha executaria como fórmula um texto que começa assim.
FORMULA_START = ("=", "+", "-", "@", "\t", "\r")


class CellError(ValueError):
    pass


@dataclass(frozen=True)
class Table:
    ignored_columns: list[str]
    # Número da linha no arquivo e o texto de cada coluna conhecida.
    rows: list[tuple[int, dict[str, str]]]


# --- escrita ---


def _safe(value: str) -> str:
    return f"'{value}" if value.startswith(FORMULA_START) else value


def _unsafe(value: str) -> str:
    return value[1:] if value.startswith("'") and value[1:].startswith(FORMULA_START) else value


def _cells(entry: MetricEntry) -> list[str]:
    def number(value: int | None) -> str:
        return "" if value is None else str(value)

    return [
        f"{entry.occurred_on:%d/%m/%Y}",
        SOURCE_LABELS[Source(entry.source)],
        _safe(entry.product.name) if entry.product else "",
        str(entry.product_id or ""),
        _safe(entry.video.title) if entry.video else "",
        str(entry.video_id or ""),
        number(entry.views),
        number(entry.clicks),
        number(entry.sales),
        "" if entry.commission is None else f"{entry.commission:.2f}".replace(".", ","),
        _safe(entry.evidence or ""),
    ]


def write_csv(entries: Iterable[MetricEntry]) -> str:
    """Ponto e vírgula, vírgula decimal e marca UTF-8: abre certo no Excel em português."""
    output = io.StringIO()
    writer = csv.writer(output, delimiter=";", lineterminator="\r\n")
    writer.writerow(COLUMNS)
    writer.writerows(_cells(entry) for entry in entries)
    return "\ufeff" + output.getvalue()


# --- leitura ---


def _decode(raw: bytes) -> str:
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        # Padrão do Excel em Windows ao salvar como "CSV".
        text = raw.decode("cp1252", errors="replace")
    if "\x00" in text or "\ufffd" in text:
        raise FieldError("file", "O arquivo não é um CSV de texto. Salve como CSV UTF-8.")
    return text


def _column(name: str) -> str:
    return re.sub(r"[\s-]+", "_", fold(name).strip())


def _delimiter(header: str) -> str:
    def known(delimiter: str) -> int:
        return sum(_column(cell.strip('"')) in COLUMNS for cell in header.split(delimiter))

    return max(";,\t", key=known)


def read_csv(raw: bytes) -> Table:
    if len(raw) > MAX_FILE_BYTES:
        raise FieldError("file", "O arquivo passa de 1 MB. Divida em partes.")
    text = _decode(raw)
    if not text.strip():
        raise FieldError("file", "O arquivo está vazio.")
    delimiter = _delimiter(text.lstrip().split("\n", 1)[0])
    reader = csv.reader(io.StringIO(text, newline=""), delimiter=delimiter, strict=True)
    try:
        lines = [(reader.line_num, cells) for cells in reader if any(map(str.strip, cells))]
    except csv.Error as exc:
        raise FieldError(
            "file", f"Há aspas ou separadores errados na linha {reader.line_num}."
        ) from exc

    header = [_column(cell) for cell in lines[0][1]]
    known = [name for name in header if name in COLUMNS]
    if len(known) != len(set(known)):
        raise FieldError("file", "Há colunas repetidas no cabeçalho.")
    missing = [name for name in ("data", "origem") if name not in known]
    if missing or not NUMBER_COLUMNS & set(known):
        missing = missing or ["visualizacoes, cliques, vendas ou comissao"]
        raise FieldError("file", f"Faltam colunas no cabeçalho: {', '.join(missing)}.")
    if len(lines) == 1:
        raise FieldError("file", "O arquivo só tem o cabeçalho.")
    if len(lines) - 1 > MAX_ROWS:
        raise FieldError("file", f"O arquivo passa de {MAX_ROWS} linhas. Divida em partes.")
    ignored = [
        cell.strip()[:80]
        for name, cell in zip(header, lines[0][1], strict=True)
        if name not in COLUMNS and cell.strip()
    ]
    return Table(ignored, list(_rows(header, lines[1:])))


def _rows(header: list[str], lines: list) -> Iterator[tuple[int, dict[str, str]]]:
    for number, cells in lines:
        row = {
            name: _unsafe(cell.strip())
            for name, cell in zip(header, cells, strict=False)
            if name in COLUMNS
        }
        if len(cells) != len(header):
            # Um separador a mais desloca os números para a coluna errada.
            row["_shape"] = f"A linha tem {len(cells)} colunas e o cabeçalho tem {len(header)}."
        yield number, row


def parse_date(text: str) -> date:
    if match := re.fullmatch(r"(\d{2})/(\d{2})/(\d{4})", text):
        day, month, year = map(int, match.groups())
    elif match := re.fullmatch(r"(\d{4})-(\d{2})-(\d{2})", text):
        year, month, day = map(int, match.groups())
    else:
        raise CellError("Data: use dia/mês/ano, como 25/12/2026.")
    try:
        return date(year, month, day)
    except ValueError as exc:
        raise CellError(f"Data: {text} não existe.") from exc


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


def parse_money(text: str) -> Decimal | None:
    """Recusa o que tem duas leituras: 1.234 pode ser mil e tanto ou um e pouco."""
    text = re.sub(r"^R\$\s*", "", text)
    if not text:
        return None
    if re.fullmatch(r"(\d{1,3}(\.\d{3})+|\d{1,10}),\d{1,2}", text):
        return Decimal(text.replace(".", "").replace(",", "."))
    if re.fullmatch(r"\d{1,10}(\.\d{1,2})?", text):
        return Decimal(text)
    raise CellError(f"Comissão: “{text[:20]}” não está claro. Escreva como 1234,56.")
