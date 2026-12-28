import uuid
from datetime import datetime
from decimal import Decimal
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from app.core.types import CleanText
from app.modules.affiliate_links.schemas import AffiliateLinkOut
from app.modules.media.schemas import MediaOut
from app.modules.platforms.rules import Platform

MAX_ITEMS = 100


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class LandingUpdate(_Strict):
    title: Annotated[CleanText, StringConstraints(min_length=2, max_length=80)]
    intro: Annotated[CleanText, StringConstraints(max_length=400)] = ""
    published: bool
    claims_confirmed: bool = False


class ItemCreate(_Strict):
    product_id: uuid.UUID


class ItemUpdate(_Strict):
    link_id: uuid.UUID | None
    media_id: uuid.UUID | None
    description: Annotated[CleanText, StringConstraints(max_length=400)] = ""
    show_price: bool
    visible: bool
    claims_confirmed: bool = False


class ItemOrder(_Strict):
    ids: Annotated[list[uuid.UUID], Field(max_length=MAX_ITEMS)]


class ItemProduct(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    platform: Platform
    price: Decimal | None
    values_checked_at: datetime
    links: list[AffiliateLinkOut]
    media: list[MediaOut]


class LandingItemOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    product: ItemProduct
    link_id: uuid.UUID | None
    media_id: uuid.UUID | None
    description: str
    show_price: bool
    visible: bool
    # O que tira o produto da página pública, mesmo marcado como visível.
    problems: list[str]
    # O que aparece de forma reduzida, como um preço antigo omitido.
    warnings: list[str]


class LandingOut(BaseModel):
    title: str
    intro: str
    published: bool
    items: list[LandingItemOut]


# --- página pública: só o que qualquer visitante pode ver ---


class PublicItem(BaseModel):
    id: uuid.UUID
    name: str
    description: str
    platform: Platform
    platform_name: str
    url: str
    # Para onde o link leva, por extenso, antes de qualquer clique.
    destination: str
    has_image: bool
    image_credit: str | None
    price: Decimal | None
    price_checked_at: datetime | None


class PublicLanding(BaseModel):
    title: str
    intro: str
    items: list[PublicItem]
