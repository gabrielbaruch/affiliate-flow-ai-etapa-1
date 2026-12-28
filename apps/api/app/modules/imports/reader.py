"""Lê o que o usuário colou ou enviou e prepara a prévia. Não grava e não acessa a internet."""

import re
import uuid
from datetime import date
from decimal import Decimal

from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.clock import today
from app.core.csv_table import (
    CellError,
    Table,
    check_row_count,
    parse_date,
    parse_money,
    read_table,
)
from app.core.errors import FieldError
from app.core.types import fold
from app.modules.affiliate_links.models import AffiliateLink
from app.modules.categories.models import Category
from app.modules.imports.models import ImportItem
from app.modules.imports.schemas import ItemStatus, ItemValues, PreviewRow, RowStatus
from app.modules.platforms.rules import (
    RULES,
    InvalidUrlError,
    Platform,
    clean_url,
    recognize_url,
)
from app.modules.products.models import Product

MAX_ROWS = 1000
MAX_TEXT = 200_000
COLUMNS = (
    "url_original",
    "url_afiliado",
    "plataforma",
    "nome",
    "descricao",
    "preco",
    "imagem",
    "categoria",
    "vendedor",
    "avaliacao",
    "comissao",
    "verificado_em",
)
LABELS = {
    "name": "Nome",
    "description": "Descrição",
    "price": "Preço",
    "image_url": "Imagem",
    "category": "Categoria",
    "seller": "Vendedor",
    "rating": "Avaliação",
    "commission_percent": "Comissão",
    "product_url": "URL original",
    "affiliate_url": "URL de afiliado",
}
PLATFORMS = {fold(rules.label): platform for platform, rules in RULES.items()} | {
    platform.value: platform for platform in Platform
}


def pending_of(*sources: object) -> list[str]:
    """Dados que nenhuma das partes traz."""

    def filled(field: str) -> bool:
        column = "category_id" if field == "category" else field
        return any(getattr(source, column, None) is not None for source in sources)

    return [field for field in LABELS if not filled(field)]


# --- entrada ---


def table_from_text(text: str) -> Table:
    """Aceita um endereço por linha ou o texto de compartilhamento com o endereço no meio."""
    if len(text) > MAX_TEXT:
        raise FieldError("text", "O texto é longo demais. Divida em partes.")
    rows: list[tuple[int, dict[str, str]]] = []
    for number, line in enumerate(text.splitlines(), 1):
        # O ponto ou a vírgula no fim pertence à frase, não ao endereço.
        found = [url.rstrip(".,;)") for url in re.findall(r"https?://\S+", line, re.IGNORECASE)]
        if not found and line.strip():
            found = [line.strip()]
        rows += [(number, {"url_original": url}) for url in found]
    if not rows:
        raise FieldError("text", "Cole ao menos um endereço.")
    if len(rows) > MAX_ROWS:
        raise FieldError("text", f"São mais de {MAX_ROWS} endereços. Divida em partes.")
    return Table([], rows)


def table_from_csv(raw: bytes) -> Table:
    known, table = read_table(raw, COLUMNS)
    if not known & {"url_original", "url_afiliado"}:
        raise FieldError("file", "Falta a coluna url_original ou url_afiliado no cabeçalho.")
    check_row_count(table, MAX_ROWS)
    return table


# --- leitura de cada linha ---


class _Known:
    """O que já existe no cadastro e na fila."""

    def __init__(self, db: Session) -> None:
        self.products: dict[tuple[str, str], tuple[uuid.UUID, str]] = {}
        self.deleted: set[tuple[str, str]] = set()
        columns = (
            Product.platform,
            Product.external_id,
            Product.id,
            Product.name,
            Product.deleted_at,
        )
        for platform, external_id, product_id, name, deleted_at in db.execute(select(*columns)):
            if deleted_at is None:
                self.products[platform, external_id] = (product_id, name)
            else:
                self.deleted.add((platform, external_id))
        self.links = dict(
            db.execute(
                select(AffiliateLink.url, Product.name)
                .join(AffiliateLink.product)
                .where(AffiliateLink.deleted_at.is_(None))
            ).all()
        )
        self.queued: dict[object, str] = {}
        for item in db.execute(
            select(
                ImportItem.platform,
                ImportItem.external_id,
                ImportItem.affiliate_url,
                ImportItem.product_id,
            ).where(ImportItem.status == ItemStatus.PENDING)
        ):
            if item.external_id and item.product_id is None:
                self.queued[item.platform, item.external_id] = "Já está na fila de importação."
            if item.affiliate_url:
                self.queued[item.affiliate_url] = "Este link já está na fila de importação."
        self.categories = {
            row.name_key: (row.id, row.name)
            for row in db.execute(
                select(Category.name_key, Category.id, Category.name).where(
                    Category.deleted_at.is_(None)
                )
            )
        }


def _percent(text: str) -> Decimal | None:
    return parse_money("Comissão", text.removesuffix("%").strip())


def _checked_on(text: str) -> date | None:
    if not text:
        return None
    value = parse_date(text)
    if value > today():
        raise CellError("Data: a verificação está no futuro.")
    return value


def _explain(error: dict) -> str:
    message = error["msg"].removeprefix("Value error, ")
    known = {
        "string_too_long": "texto longo demais.",
        "string_too_short": "texto curto demais.",
        "too_long": "texto longo demais.",
        "too_short": "texto curto demais.",
        "greater_than": "precisa ser maior que zero.",
        "greater_than_equal": "não pode ser negativa.",
        "less_than_equal": "valor grande demais.",
    }
    field = next((LABELS[part] for part in error["loc"] if part in LABELS), None)
    message = known.get(error["type"], message)
    return f"{field}: {message}" if field else message


def _urls(row: PreviewRow, cells: dict[str, str]) -> None:
    """Reconhece os endereços. Um link de afiliado na coluna errada é entendido como tal."""
    original = clean_url(cells.get("url_original", ""))
    affiliate = clean_url(cells.get("url_afiliado", ""))
    row.url = (original or affiliate)[:300]
    if not original and not affiliate:
        raise CellError("Falta o endereço.")
    platforms = set()
    if original:
        try:
            found = recognize_url(original)
        except InvalidUrlError as exc:
            raise CellError(str(exc)) from exc
        platforms.add(found.platform)
        if not found.is_affiliate:
            row.product_url, row.external_id = original, found.external_id
        elif affiliate:
            raise CellError("URL original: é um link de afiliado. Use o endereço do anúncio.")
        else:
            row.affiliate_url = original
    if affiliate:
        try:
            found = recognize_url(affiliate)
        except InvalidUrlError as exc:
            raise CellError(f"URL de afiliado: {exc}") from exc
        if not found.is_affiliate:
            raise CellError("URL de afiliado: é a página do anúncio, não um link de afiliado.")
        platforms.add(found.platform)
        row.affiliate_url = affiliate
    if name := cells.get("plataforma", ""):
        declared = PLATFORMS.get(" ".join(fold(name).split()))
        if declared is None:
            raise CellError("Plataforma: use Shopee ou Mercado Livre.")
        platforms.add(declared)
    if len(platforms) > 1:
        raise CellError("As plataformas da linha não combinam.")
    row.platform = platforms.pop()


def _find_repeated(row: PreviewRow, known: _Known, seen: dict[object, int]) -> str | None:
    """Devolve o motivo se a linha for repetida; ajusta a linha se só faltar o link."""
    key = (row.platform.value, row.external_id) if row.external_id else None
    link = row.affiliate_url
    for part in (key, link):
        if part and part in seen:
            return f"Repetida: igual à linha {seen[part]}."
    if link and link in known.links:
        return f"Este link já está cadastrado em: {known.links[link][:80]}."
    if link and link in known.queued:
        return known.queued[link]
    if key and key in known.products:
        row.product_id, row.product_name = known.products[key]
        if not link:
            return f"Já cadastrado: {row.product_name[:80]}."
        row.warnings.append("O produto já existe: só o link de afiliado será adicionado.")
        return None
    if key and key in known.queued:
        return known.queued[key]
    if key and key in known.deleted:
        row.warnings.append("Há um produto excluído com este anúncio. Você pode restaurá-lo.")
    return None


def _read_values(row: PreviewRow, cells: dict[str, str], known: _Known) -> list[str]:
    errors: list[str] = []

    def attempt(parse, *args):
        try:
            return parse(*args)
        except CellError as exc:
            errors.append(str(exc))
            return None

    def cell(name: str) -> str:
        return cells.get(name, "")

    values = {
        "name": cell("nome") or None,
        "description": cell("descricao") or None,
        "price": attempt(parse_money, "Preço", cell("preco")),
        "image_url": cell("imagem") or None,
        "seller": cell("vendedor") or None,
        "rating": attempt(parse_money, "Avaliação", cell("avaliacao")),
        "commission_percent": attempt(_percent, cell("comissao")),
    }
    row.checked_on = attempt(_checked_on, cell("verificado_em"))
    if name := cell("categoria"):
        category = known.categories.get(fold(name))
        if category:
            values["category_id"], row.category_name = category
        else:
            row.warnings.append(f"A categoria “{name[:80]}” não existe e ficará pendente.")
    try:
        row.values = ItemValues(**values)
    except ValidationError as exc:
        errors += [_explain(error) for error in exc.errors()]
    return errors


def evaluate(db: Session, table: Table) -> list[PreviewRow]:
    known = _Known(db)
    seen: dict[object, int] = {}
    rows = []
    for line, cells in table.rows:
        row = PreviewRow(line=line, status=RowStatus.ERROR)
        rows.append(row)
        if shape := cells.get("_shape"):
            row.messages = [shape]
            continue
        try:
            _urls(row, cells)
        except CellError as exc:
            row.messages = [str(exc)]
            continue
        if reason := _find_repeated(row, known, seen):
            row.status, row.messages, row.warnings = RowStatus.DUPLICATE, [reason], []
            continue
        if errors := _read_values(row, cells, known):
            row.messages, row.values = errors, None
            continue
        row.status = RowStatus.NEW
        # Se só falta ligar o link a um produto que já existe, nada mais é pedido.
        row.pending = [] if row.product_id else pending_of(row, row.values)
        if row.external_id:
            seen.setdefault((row.platform.value, row.external_id), line)
        if row.affiliate_url:
            seen.setdefault(row.affiliate_url, line)
    return rows
