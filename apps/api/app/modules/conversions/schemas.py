import uuid
from datetime import datetime
from enum import StrEnum
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from app.core.types import CleanText
from app.modules.affiliate_links.schemas import Label
from app.modules.platforms.rules import Platform

MAX_BATCH = 100
Ids = Annotated[list[uuid.UUID], Field(min_length=1, max_length=MAX_BATCH)]


class ConversionStatus(StrEnum):
    OPEN = "open"
    COMPLETED = "completed"
    CANCELLED = "cancelled"


class AssistantOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    platform: Platform
    portal_url: str
    portal_label: str
    steps: list[str]
    batch_note: str
    automatic_unavailable_reason: str


class ConversionCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    product_ids: Ids


class ConvertedProduct(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    deleted_at: datetime | None


class ConversionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    product: ConvertedProduct
    platform: Platform
    status: ConversionStatus
    original_url: str
    converted_url: str | None
    created_at: datetime
    closed_at: datetime | None


class MatchRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    platform: Platform
    # Pedidos na ordem em que os endereços foram copiados.
    conversion_ids: Ids
    text: Annotated[CleanText, StringConstraints(min_length=1, max_length=200_000)]


class MatchKind(StrEnum):
    # A própria linha traz a página do produto.
    IDENTIFIED = "identified"
    # Só a posição na lista indica o produto: a pessoa confere.
    ORDER = "order"
    # Não dá para saber: a pessoa escolhe.
    UNKNOWN = "unknown"
    REFUSED = "refused"


class Match(BaseModel):
    line: int
    url: str
    kind: MatchKind
    conversion_id: uuid.UUID | None = None
    message: str | None = None


class MatchResult(BaseModel):
    matches: list[Match]
    # Linhas sem nenhum link de afiliado, como o cabeçalho de uma planilha.
    ignored_lines: int


class Pair(BaseModel):
    model_config = ConfigDict(extra="forbid")

    conversion_id: uuid.UUID
    url: CleanText


class ConversionComplete(BaseModel):
    model_config = ConfigDict(extra="forbid")

    pairs: Annotated[list[Pair], Field(min_length=1, max_length=MAX_BATCH)]
    label: Label | None = None
    official_confirmed: Literal[True]
