import uuid
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from app.core.types import CleanText, Name
from app.modules.content.schemas import ContentFields
from app.modules.platforms.rules import StoreUrl
from app.modules.video.schemas import VoiceKey

DURATIONS = (90, 60, 45, 30, 15)
Duration = Literal[15, 30, 45, 60, 90]


class AdStart(BaseModel):
    """Só o link é obrigatório; o nome é pedido quando o endereço não o traz."""

    model_config = ConfigDict(extra="forbid")

    link: Annotated[StoreUrl, StringConstraints(min_length=1)]
    note: Annotated[CleanText, StringConstraints(max_length=5000)] = ""
    affiliate_url: StoreUrl | None = None
    official_confirmed: bool = False
    name: Name | None = None


class AdStarted(BaseModel):
    product_id: uuid.UUID
    name: str
    # Falso quando o produto já estava cadastrado.
    created: bool


class Finding(BaseModel):
    key: str
    label: str
    items: list[str]


class Analysis(BaseModel):
    product_id: uuid.UUID
    commercial_name: str
    # Veio do cadastro, do texto do link ou do que a pessoa colou.
    confirmed: list[Finding]
    # Conhecimento geral sobre o tipo de produto. Precisa de conferência.
    suggested: list[Finding]
    # O que faria diferença e ainda falta.
    missing: list[str]
    images: int


class AdRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    kind: Literal["description", "commercial"]
    # Outro número traz outro gancho.
    variant: Annotated[int, Field(ge=0, le=1000)] = 0


class AdText(ContentFields):
    content_id: uuid.UUID
    kind: Literal["description", "commercial"]
    seconds: int | None
    version: int


class MontageRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    content_id: uuid.UUID
    voice: VoiceKey | None = None


class MontageCreated(BaseModel):
    video_id: uuid.UUID
    seconds: float
