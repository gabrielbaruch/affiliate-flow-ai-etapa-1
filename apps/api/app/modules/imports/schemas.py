import uuid
from datetime import date, datetime
from decimal import Decimal
from enum import StrEnum

from pydantic import BaseModel, ConfigDict

from app.core.types import CleanText, Name
from app.modules.categories.schemas import CategoryOut
from app.modules.platforms.rules import Platform
from app.modules.products.schemas import (
    Description,
    FieldCheck,
    ImageUrl,
    Percent,
    Price,
    Rating,
    Seller,
)


class RowStatus(StrEnum):
    NEW = "new"
    DUPLICATE = "duplicate"
    ERROR = "error"


class ItemStatus(StrEnum):
    PENDING = "pending"
    COMPLETED = "completed"
    DISCARDED = "discarded"


class ItemValues(BaseModel):
    """Dados do anúncio, com as mesmas regras do cadastro de produto. Todos podem faltar."""

    model_config = ConfigDict(extra="forbid")

    name: Name | None = None
    description: Description | None = None
    price: Price | None = None
    image_url: ImageUrl | None = None
    category_id: uuid.UUID | None = None
    seller: Seller | None = None
    rating: Rating | None = None
    commission_percent: Percent | None = None


class ItemUpdate(ItemValues):
    """Altera só os campos enviados."""

    product_url: CleanText | None = None
    affiliate_url: CleanText | None = None


class ItemComplete(BaseModel):
    model_config = ConfigDict(extra="forbid")

    # Produto que já existe e vai receber o link de afiliado.
    product_id: uuid.UUID | None = None
    official_confirmed: bool = False


class ReadyComplete(BaseModel):
    model_config = ConfigDict(extra="forbid")

    official_confirmed: bool = False


class PreviewRow(BaseModel):
    line: int
    status: RowStatus
    messages: list[str] = []
    warnings: list[str] = []
    # O endereço como veio, para localizar a linha.
    url: str = ""
    platform: Platform | None = None
    product_url: str | None = None
    external_id: str | None = None
    affiliate_url: str | None = None
    # Produto já cadastrado que vai receber o link.
    product_id: uuid.UUID | None = None
    product_name: str | None = None
    category_name: str | None = None
    values: ItemValues | None = None
    checked_on: date | None = None
    pending: list[str] = []


class ImportPreview(BaseModel):
    label: str
    digest: str
    counts: dict[RowStatus, int]
    ignored_columns: list[str]
    rows: list[PreviewRow]


class BatchOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    source: str
    label: str
    created_count: int
    skipped_count: int
    created_at: datetime
    undone_at: datetime | None


class ItemProduct(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    deleted_at: datetime | None


class ItemOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    batch_id: uuid.UUID
    line: int
    status: ItemStatus
    platform: Platform
    product_url: str | None
    external_id: str | None
    affiliate_url: str | None
    product: ItemProduct | None
    name: str | None
    description: str | None
    price: Decimal | None
    image_url: str | None
    category: CategoryOut | None
    seller: str | None
    rating: Decimal | None
    commission_percent: Decimal | None
    field_checks: dict[str, FieldCheck]
    created_at: datetime
    updated_at: datetime
    # Dados ainda sem preenchimento, e se já dá para concluir.
    pending: list[str]
    ready: bool


class ItemFailure(BaseModel):
    id: uuid.UUID
    label: str
    message: str


class ReadyResult(BaseModel):
    completed: int
    failures: list[ItemFailure]
    # Prontos que ficaram para outra rodada, para a resposta não demorar.
    remaining: int
