import uuid
from datetime import date, datetime
from enum import StrEnum
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from app.core.types import CleanText, Name


class MediaKind(StrEnum):
    IMAGE = "image"
    VIDEO = "video"
    AUDIO = "audio"


class MediaOrigin(StrEnum):
    OWN = "own"
    PLATFORM = "platform_affiliate_material"
    SELLER = "seller"
    STOCK = "stock_library"
    OTHER = "other"


class MediaLicense(StrEnum):
    """Só licenças compatíveis com divulgação comercial."""

    OWN_RIGHTS = "own_rights"
    AFFILIATE_PROGRAM = "affiliate_program_terms"
    PERMISSION = "written_permission"
    COMMERCIAL = "commercial_license"
    CC_BY = "cc_by"
    PUBLIC_DOMAIN = "public_domain"


ShortText = Annotated[CleanText, StringConstraints(max_length=300)]
SourceUrl = Annotated[CleanText, StringConstraints(max_length=2048)]


class MediaMetadata(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: Name
    origin: MediaOrigin
    source_url: SourceUrl | None = None
    license: MediaLicense
    license_note: ShortText | None = None
    attribution: ShortText | None = None
    license_expires_on: date | None = None
    product_ids: Annotated[list[uuid.UUID], Field(max_length=50)] = []


class MediaUpdate(MediaMetadata):
    """Substitui todos os metadados. O arquivo não muda; para outro arquivo, envie outra mídia."""

    # Exigido quando origem, licença, atribuição, fonte ou prazo mudam.
    rights_confirmed: Literal[True] | None = None


class MediaOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    title: str
    kind: MediaKind
    content_type: str
    size_bytes: int
    width: int | None
    height: int | None
    duration_ms: int | None
    origin: MediaOrigin
    source_url: str | None
    license: MediaLicense
    license_note: str | None
    attribution: str | None
    license_expires_on: date | None
    license_expired: bool
    license_proven: bool
    proof_sent_at: datetime | None
    rights_confirmed_at: datetime
    created_at: datetime
    deleted_at: datetime | None


class LinkedProduct(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str


class MediaDetail(MediaOut):
    products: list[LinkedProduct]
