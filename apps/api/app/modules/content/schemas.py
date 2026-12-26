import re
import uuid
from datetime import datetime
from typing import Annotated, Literal, Self

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    field_validator,
    model_validator,
)

from app.core.types import CleanText, Name, fold
from app.modules.content.claims import Issue
from app.modules.platforms.rules import Platform

Line = Annotated[CleanText, StringConstraints(max_length=300)]
Script = Annotated[CleanText, StringConstraints(max_length=8000)]
Caption = Annotated[CleanText, StringConstraints(max_length=2200)]
VersionNumber = Annotated[int, Field(ge=1, le=1_000_000)]


class ContentFields(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    title: Name
    hook: Line = ""
    script: Script = ""
    cta: Line = ""
    caption: Caption = ""
    hashtags: Annotated[list[CleanText], Field(max_length=30)] = []

    @field_validator("hashtags")
    @classmethod
    def _normalize_hashtags(cls, value: list[str]) -> list[str]:
        unique: dict[str, str] = {}
        for raw in value:
            tag = "#" + raw.lstrip("#")
            if not re.fullmatch(r"#\w{2,50}", tag) or tag[1:].isdigit():
                raise ValueError("Use só letras, números e _ em cada hashtag, sem espaços.")
            unique.setdefault(fold(tag), tag)
        return list(unique.values())

    @property
    def texts(self) -> dict[str, str]:
        return self.model_dump(include={"title", "hook", "script", "cta", "caption"})


class _Saved(ContentFields):
    model_config = ConfigDict(extra="forbid")

    claims_confirmed: bool = False

    @model_validator(mode="after")
    def _has_text(self) -> Self:
        if not any((self.hook, self.script, self.cta, self.caption)):
            raise ValueError("Preencha ao menos um texto: gancho, roteiro, CTA ou legenda.")
        return self


class ContentCreate(_Saved):
    product_id: uuid.UUID
    # Vazios no modo manual.
    provider: str | None = None
    model: str | None = None


class VersionCreate(_Saved):
    # Versão que estava na tela; evita sobrescrever uma alteração feita em outra aba.
    base_version: VersionNumber


class VersionRestore(BaseModel):
    base_version: VersionNumber


class ReviewRequest(ContentFields):
    model_config = ConfigDict(extra="forbid")

    product_id: uuid.UUID


class DraftRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    provider: str = "templates"
    model: str
    tone: Literal["direct", "relaxed"] = "direct"
    include_price: bool = False
    count: Annotated[int, Field(ge=1, le=5)] = 3
    offset: Annotated[int, Field(ge=0, le=100_000)] = 0


class ModelOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    key: str
    label: str
    description: str
    unavailable_reason: str | None


class ProviderOut(BaseModel):
    key: str
    label: str
    models: list[ModelOut]


class ContentProduct(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    platform: Platform


class VersionOut(ContentFields):
    number: int
    origin: Literal["manual", "generated", "restored"]
    provider: str | None
    model: str | None
    restored_from: int | None
    claims_confirmed_at: datetime | None
    created_at: datetime


class ContentListItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    title: str
    current_version: int
    created_at: datetime
    updated_at: datetime
    deleted_at: datetime | None
    product: ContentProduct


class ContentDetail(ContentListItem):
    current: VersionOut
    # Recalculado a cada leitura: aponta, por exemplo, um preço que mudou depois.
    issues: list[Issue]
