import uuid
from datetime import datetime
from typing import Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, StringConstraints, model_validator

from app.core.types import CleanText
from app.modules.platforms.rules import Platform, StoreUrl

Label = Annotated[CleanText, StringConstraints(max_length=80)]


class AffiliateLinkCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    url: StoreUrl
    label: Label | None = None
    official_confirmed: Literal[True]


class AffiliateLinkUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    url: StoreUrl | None = None
    label: Label | None = None
    official_confirmed: Literal[True] | None = None

    @model_validator(mode="after")
    def _new_url_needs_confirmation(self) -> Self:
        if "url" in self.model_fields_set:
            if self.url is None:
                raise ValueError("O link não pode ficar vazio.")
            if not self.official_confirmed:
                raise ValueError("Confirme que o novo link foi gerado no programa oficial.")
        return self


class AffiliateLinkOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    product_id: uuid.UUID
    url: str
    label: str | None
    official_confirmed_at: datetime
    created_at: datetime


class LinkedProduct(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    platform: Platform


class AffiliateLinkListItem(AffiliateLinkOut):
    product: LinkedProduct
