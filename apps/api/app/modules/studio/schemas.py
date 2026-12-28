import uuid
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, StringConstraints

from app.core.types import CleanText
from app.modules.studio.styles import STYLES
from app.modules.video.schemas import TemplateKey, VideoListItem, VoiceKey

DURATIONS = (15, 30, 45, 60)
MAX_VERSIONS = 3


def _known_style(value: str) -> str:
    if value not in STYLES:
        raise ValueError("Estilo não encontrado.")
    return value


ShortName = Annotated[CleanText, StringConstraints(min_length=2, max_length=60)]


class StudioInputs(BaseModel):
    model_config = ConfigDict(extra="forbid")

    # Como chamar o produto no vídeo; o nome do anúncio costuma ser longo demais.
    name: ShortName
    situation: Annotated[CleanText, StringConstraints(max_length=90)] = ""
    include_price: bool = False
    compare_product_id: uuid.UUID | None = None
    compare_name: ShortName | None = None
    before_media_id: uuid.UUID | None = None
    after_media_id: uuid.UUID | None = None
    # Quando, onde e como o antes e depois foi registrado.
    evidence_note: Annotated[CleanText, StringConstraints(max_length=500)] = ""
    evidence_confirmed: bool = False


class StudioCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    product_id: uuid.UUID
    style: Annotated[str, AfterValidator(_known_style)]
    target_seconds: Literal[15, 30, 45, 60] = 30
    # Vazio usa o modelo indicado para o estilo.
    template: TemplateKey | None = None
    voice: VoiceKey | None = None
    voice_speed: Annotated[int, Field(ge=80, le=130)] = 105
    versions: Annotated[int, Field(ge=1, le=MAX_VERSIONS)] = 1
    inputs: StudioInputs


class StudioStyle(BaseModel):
    key: str
    label: str
    description: str
    template: str
    needs: str | None
    # Tempo pedido e o que os dados do produto devem render, em segundos.
    estimates: dict[int, float]
    silent_estimates: dict[int, float]
    unavailable_reason: str | None


class VoiceOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    key: str
    label: str
    description: str


class CapabilityOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    kind: str
    label: str
    unavailable_reason: str | None


class VoiceStatus(BaseModel):
    voices: list[VoiceOut]
    unavailable_reason: str | None


class StudioAnalysis(BaseModel):
    """O que há no cadastro para fazer um vídeo deste produto."""

    suggested_name: str
    features: int
    images: int
    clips: int
    # O que melhoraria o vídeo e ainda falta.
    missing: list[str]
    styles: list[StudioStyle]
    durations: list[int]
    voice: VoiceStatus
    capabilities: list[CapabilityOut]


class StudioCreated(BaseModel):
    videos: list[VideoListItem]
    # Quanto cada versão ficou, em segundos.
    seconds: list[float]
