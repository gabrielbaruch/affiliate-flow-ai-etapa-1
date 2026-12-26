"""Leitura e escrita de planilhas CSV, comum aos módulos que importam arquivos."""

import csv
import io
import re
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from app.core.errors import FieldError
from app.core.types import fold

MAX_FILE_BYTES = 1024 * 1024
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


def safe_text(value: str) -> str:
    return f"'{value}" if value.startswith(FORMULA_START) else value


def _unsafe(value: str) -> str:
    return value[1:] if value.startswith("'") and value[1:].startswith(FORMULA_START) else value


def write_table(columns: Iterable[str], rows: Iterable[list[str]]) -> str:
    """Ponto e vírgula, vírgula decimal e marca UTF-8: abre certo no Excel em português."""
    output = io.StringIO()
    writer = csv.writer(output, delimiter=";", lineterminator="\r\n")
    writer.writerow(columns)
    writer.writerows(rows)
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


def _delimiter(header: str, columns: Iterable[str]) -> str:
    def known(delimiter: str) -> int:
        return sum(_column(cell.strip('"')) in columns for cell in header.split(delimiter))

    return max(";,\t", key=known)


def read_table(raw: bytes, columns: Iterable[str]) -> tuple[set[str], Table]:
    """Devolve as colunas conhecidas presentes e as linhas. Cada módulo exige as suas."""
    if len(raw) > MAX_FILE_BYTES:
        raise FieldError("file", "O arquivo passa de 1 MB. Divida em partes.")
    text = _decode(raw)
    if not text.strip():
        raise FieldError("file", "O arquivo está vazio.")
    delimiter = _delimiter(text.lstrip().split("\n", 1)[0], columns)
    reader = csv.reader(io.StringIO(text, newline=""), delimiter=delimiter, strict=True)
    try:
        lines = [(reader.line_num, cells) for cells in reader if any(map(str.strip, cells))]
    except csv.Error as exc:
        raise FieldError(
            "file", f"Há aspas ou separadores errados na linha {reader.line_num}."
        ) from exc

    header = [_column(cell) for cell in lines[0][1]]
    known = [name for name in header if name in columns]
    if len(known) != len(set(known)):
        raise FieldError("file", "Há colunas repetidas no cabeçalho.")
    ignored = [
        cell.strip()[:80]
        for name, cell in zip(header, lines[0][1], strict=True)
        if name not in columns and cell.strip()
    ]
    return set(known), Table(ignored, list(_rows(header, lines[1:], columns)))


def _rows(
    header: list[str], lines: list, columns: Iterable[str]
) -> Iterator[tuple[int, dict[str, str]]]:
    for number, cells in lines:
        row = {
            name: _unsafe(cell.strip())
            for name, cell in zip(header, cells, strict=False)
            if name in columns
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


def parse_money(label: str, text: str) -> Decimal | None:
    """Recusa o que tem duas leituras: 1.234 pode ser mil e tanto ou um e pouco."""
    text = re.sub(r"^R\$\s*", "", text)
    if not text:
        return None
    if re.fullmatch(r"(\d{1,3}(\.\d{3})+|\d{1,10}),\d{1,2}", text):
        return Decimal(text.replace(".", "").replace(",", "."))
    if re.fullmatch(r"\d{1,10}(\.\d{1,2})?", text):
        return Decimal(text)
    raise CellError(f"{label}: “{text[:20]}” não está claro. Escreva como 1234,56.")


def check_row_count(table: Table, max_rows: int) -> None:
    if not table.rows:
        raise FieldError("file", "O arquivo só tem o cabeçalho.")
    if len(table.rows) > max_rows:
        raise FieldError("file", f"O arquivo passa de {max_rows} linhas. Divida em partes.")
