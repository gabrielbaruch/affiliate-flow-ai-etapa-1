import uuid
from datetime import date, datetime
from decimal import Decimal
from enum import StrEnum
from typing import Annotated, Self

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    model_validator,
)

from app.core.clock import today
from app.core.types import CleanText
from app.modules.platforms.rules import Platform

FIRST_DATE = date(2000, 1, 1)


class Source(StrEnum):
    """Onde o usuário leu os números."""

    TIKTOK = "tiktok"
    INSTAGRAM = "instagram"
    SHOPEE = "shopee"
    MERCADO_LIVRE = "mercado_livre"
    OTHER = "other"


SOURCE_LABELS = {
    Source.TIKTOK: "TikTok",
    Source.INSTAGRAM: "Instagram",
    Source.SHOPEE: "Shopee",
    Source.MERCADO_LIVRE: "Mercado Livre",
    Source.OTHER: "Outra",
}
METRICS = ("views", "clicks", "sales", "commission")


def _plausible_date(value: date) -> date:
    if value > today():
        raise ValueError("A data está no futuro.")
    if value < FIRST_DATE:
        raise ValueError("A data é antiga demais.")
    return value


Count = Annotated[int, Field(ge=0, le=1_000_000_000_000)]
Money = Annotated[Decimal, Field(ge=0, le=Decimal("9999999999.99"), decimal_places=2)]


class EntryValues(BaseModel):
    """Regras de um registro, as mesmas no formulário e na importação."""

    model_config = ConfigDict(extra="forbid")

    occurred_on: Annotated[date, AfterValidator(_plausible_date)]
    source: Source
    product_id: uuid.UUID | None = None
    video_id: uuid.UUID | None = None
    views: Count | None = None
    clicks: Count | None = None
    sales: Count | None = None
    commission: Money | None = None
    evidence: Annotated[CleanText, StringConstraints(max_length=300)] | None = None

    @model_validator(mode="after")
    def _has_metric(self) -> Self:
        if all(getattr(self, metric) is None for metric in METRICS):
            raise ValueError("Informe ao menos um número: visualizações, cliques, vendas...")
        return self


class EntryInput(EntryValues):
    # Aceita gravar mesmo havendo outro registro com os mesmos números no mesmo dia.
    similar_confirmed: bool = False


class NamedRef(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    platform: Platform
    deleted_at: datetime | None


class TitledRef(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    title: str
    deleted_at: datetime | None


class EntryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    occurred_on: date
    source: Source
    product: NamedRef | None
    video: TitledRef | None
    views: int | None
    clicks: int | None
    sales: int | None
    commission: Decimal | None
    evidence: str | None
    import_id: uuid.UUID | None
    created_at: datetime
    updated_at: datetime
    deleted_at: datetime | None
    warnings: list[str]


# --- resumo ---


class Totals(BaseModel):
    """Nulo quando nenhum registro informa o número; zero só quando alguém informou zero."""

    views: int | None
    clicks: int | None
    sales: int | None
    commission: Decimal | None
    records: int


class Rate(BaseModel):
    """Calculada só com os registros que têm os dois números."""

    value: Decimal | None
    records: int


class Bucket(Totals):
    start: date
    end: date


class Group(Totals):
    # Vazio para o que foi registrado sem produto ou sem vídeo.
    id: uuid.UUID | None
    label: str | None
    deleted: bool = False


class SourceTotals(Totals):
    source: Source


class Summary(BaseModel):
    totals: Totals
    click_rate: Rate
    sale_rate: Rate
    commission_per_sale: Rate
    grain: str
    series: list[Bucket]
    by_product: list[Group]
    by_video: list[Group]
    by_source: list[SourceTotals]


class Options(BaseModel):
    products: list[NamedRef]
    videos: list[TitledRef]


# --- importação ---


class RowStatus(StrEnum):
    NEW = "new"
    DUPLICATE = "duplicate"
    CONFLICT = "conflict"
    ERROR = "error"


class ImportRow(BaseModel):
    line: int
    status: RowStatus
    # O que impede gravar a linha.
    messages: list[str]
    warnings: list[str] = []
    # Texto original de cada coluna conhecida.
    cells: dict[str, str]
    values: EntryValues | None = None
    product_name: str | None = None
    video_title: str | None = None


class ImportPreview(BaseModel):
    filename: str
    # Identifica exatamente o que foi mostrado; a confirmação precisa devolvê-lo.
    digest: str
    counts: dict[RowStatus, int]
    ignored_columns: list[str]
    already_imported_at: datetime | None
    # Soma do que será gravado, para conferir com o relatório de origem.
    totals: Totals
    rows: list[ImportRow]


class ImportOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    filename: str
    created_count: int
    skipped_count: int
    created_at: datetime
    undone_at: datetime | None
