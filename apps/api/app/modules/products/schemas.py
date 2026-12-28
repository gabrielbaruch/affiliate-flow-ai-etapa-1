import uuid
from datetime import datetime
from decimal import Decimal
from enum import StrEnum
from typing import Annotated, Self

from pydantic import (
    AfterValidator,
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    model_validator,
)

from app.core.types import CleanText, Name
from app.modules.affiliate_links.schemas import AffiliateLinkOut
from app.modules.categories.schemas import CategoryOut
from app.modules.media.schemas import MediaOut
from app.modules.platforms.rules import InvalidUrlError, Platform, StoreUrl, check_url
from app.modules.products.scoring import Score

Price = Annotated[Decimal, Field(gt=0, le=Decimal("9999999.99"), decimal_places=2)]
Percent = Annotated[Decimal, Field(ge=0, le=100, decimal_places=2)]
Feature = Annotated[
    CleanText, StringConstraints(min_length=2, max_length=200, pattern=r"^[^\n\t]+$")
]
Features = Annotated[list[Feature], Field(max_length=20)]
Notes = Annotated[CleanText, StringConstraints(max_length=2000)]


Description = Annotated[CleanText, StringConstraints(max_length=5000)]
Seller = Annotated[CleanText, StringConstraints(max_length=200)]
Rating = Annotated[Decimal, Field(ge=0, le=5, decimal_places=2)]


def _image_address(value: str) -> str:
    try:
        check_url(value)
    except InvalidUrlError as exc:
        raise ValueError(str(exc)) from exc
    return value


ImageUrl = Annotated[CleanText, AfterValidator(_image_address)]


class FieldSource(StrEnum):
    """De onde veio o dado. O que o sistema leu ou sugeriu fica separado do que foi informado."""

    MANUAL = "manual"
    CSV = "csv"
    # Lido no texto do endereço do anúncio.
    LINK = "link"
    # Deduzido pelo nome do produto; falta alguém confirmar.
    SUGGESTION = "suggestion"


class FieldCheck(BaseModel):
    source: FieldSource
    checked_at: datetime


class ProductSort(StrEnum):
    RECENT = "recent"
    NAME = "name"
    PRICE_ASC = "price_asc"
    PRICE_DESC = "price_desc"
    COMMISSION = "commission"
    SCORE = "score"


class ProductCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: Name
    platform: Platform
    product_url: StoreUrl
    category_id: uuid.UUID | None = None
    price: Price | None = None
    commission_percent: Percent | None = None
    features: Features = []
    description: Description | None = None
    seller: Seller | None = None
    rating: Rating | None = None
    image_url: ImageUrl | None = None
    notes: Notes | None = None


class ProductUpdate(BaseModel):
    """Altera só os campos enviados. A plataforma não muda depois do cadastro."""

    model_config = ConfigDict(extra="forbid")

    name: Name | None = None
    product_url: StoreUrl | None = None
    category_id: uuid.UUID | None = None
    price: Price | None = None
    commission_percent: Percent | None = None
    features: Features | None = None
    description: Description | None = None
    seller: Seller | None = None
    rating: Rating | None = None
    image_url: ImageUrl | None = None
    notes: Notes | None = None
    # A versão que a pessoa estava vendo. Se outra aba salvou depois, nada é gravado por cima.
    base_updated_at: AwareDatetime | None = None

    @model_validator(mode="after")
    def _required_fields_stay_filled(self) -> Self:
        for field in ("name", "product_url", "features"):
            if field in self.model_fields_set and getattr(self, field) is None:
                raise ValueError("Nome, URL do produto e características não aceitam valor nulo.")
        return self


class SimilarProduct(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str


class ProductOut(BaseModel):
    id: uuid.UUID
    name: str
    platform: Platform
    product_url: str
    external_id: str
    category: CategoryOut | None
    price: Decimal | None
    commission_percent: Decimal | None
    values_checked_at: datetime
    features: list[str]
    description: str | None
    seller: str | None
    rating: Decimal | None
    image_url: str | None
    field_checks: dict[str, FieldCheck]
    # Dados do anúncio ainda sem preenchimento.
    pending: list[str]
    notes: str | None
    created_at: datetime
    updated_at: datetime
    deleted_at: datetime | None
    links: list[AffiliateLinkOut]
    media: list[MediaOut]
    score: Score
    # Mesmo nome e mesma loja, com outro endereço. Só na consulta de um produto.
    similar: list[SimilarProduct] = []
