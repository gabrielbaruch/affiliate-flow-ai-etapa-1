import uuid
from datetime import datetime
from enum import StrEnum
from typing import Annotated, Literal

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    model_validator,
)

from app.core.types import CleanText, Name
from app.modules.content.claims import Issue
from app.modules.media.schemas import MediaOut
from app.modules.platforms.rules import Platform
from app.modules.video.overlays import drawable_text
from app.modules.video.templates import TEMPLATES
from app.modules.voice.registry import provider_of

MAX_SCENES = 30
MAX_SECONDS = 180


class JobKind(StrEnum):
    PREVIEW = "preview"
    EXPORT = "export"


class JobStatus(StrEnum):
    QUEUED = "queued"
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    CANCELED = "canceled"


def _known_template(value: str) -> str:
    if value not in TEMPLATES:
        raise ValueError("Modelo não encontrado.")
    return value


def _known_voice(value: str) -> str:
    if provider_of(value) is None:
        raise ValueError("Voz não encontrada.")
    return value


TemplateKey = Annotated[str, AfterValidator(_known_template)]
VoiceKey = Annotated[str, AfterValidator(_known_voice)]
Move = Literal["zoom_in", "zoom_out", "pan_left", "pan_right", "pan_up", "detail"]
Transition = Literal["cut", "fade", "slide_left", "slide_up", "zoom", "circle"]
Percent = Annotated[int, Field(ge=0, le=100)]
Tenths = AfterValidator(lambda value: round(value, 1))


class Scene(BaseModel):
    model_config = ConfigDict(extra="forbid")

    media_id: uuid.UUID | None = None
    seconds: Annotated[float, Field(ge=1, le=30), Tenths] = 4
    text: Annotated[CleanText, StringConstraints(max_length=120)] = ""
    caption: Annotated[CleanText, StringConstraints(max_length=400)] = ""
    fit: Literal["cover", "contain"] = "cover"
    motion: bool = True
    clip_start: Annotated[float, Field(ge=0, le=36_000), Tenths] = 0
    clip_volume: Percent = 0
    move: Move = "zoom_in"
    # Como esta cena entra, a partir da anterior.
    transition: Transition = "cut"

    @property
    def spoken(self) -> str:
        """O que a voz lê: a legenda ou, sem ela, o texto na tela."""
        return drawable_text(self.caption or self.text)


class VideoSpec(BaseModel):
    model_config = ConfigDict(extra="forbid")

    template: TemplateKey
    disclosure: bool = True
    scenes: Annotated[list[Scene], Field(min_length=1, max_length=MAX_SCENES)]
    narration_id: uuid.UUID | None = None
    narration_volume: Percent = 100
    soundtrack_id: uuid.UUID | None = None
    soundtrack_volume: Percent = 20
    # Voz do sistema. Com ela, a fala define a duração das cenas.
    voice: VoiceKey | None = None
    voice_speed: Annotated[int, Field(ge=80, le=130)] = 100
    caption_style: Literal["block", "words"] = "block"
    pace: Literal["calm", "dynamic"] = "calm"
    effects: bool = False
    # Aviso fixo “Simulação”, obrigatório no estilo de abertura de caixa.
    simulation: bool = False
    resolution: Literal[1080, 720] = 1080

    @model_validator(mode="after")
    def _limit_duration(self) -> "VideoSpec":
        if self.seconds > MAX_SECONDS:
            raise ValueError("As cenas passam de 3 minutos no total.")
        if self.voice and self.narration_id:
            raise ValueError("Escolha a voz do sistema ou um áudio seu, não os dois.")
        return self

    @property
    def seconds(self) -> float:
        return round(sum(scene.seconds for scene in self.scenes), 1)


class VideoCreate(BaseModel):
    """Monta as cenas com a mídia local do produto e, se indicado, um conteúdo salvo."""

    model_config = ConfigDict(extra="forbid")

    product_id: uuid.UUID
    content_id: uuid.UUID | None = None
    template: TemplateKey = "fullscreen"


class VideoUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    base_revision: int
    title: Name
    spec: VideoSpec
    claims_confirmed: bool = False


class JobCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    kind: JobKind


class TemplateOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    key: str
    label: str
    description: str


class VideoProduct(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    platform: Platform


class VideoListItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    title: str
    content_id: uuid.UUID | None
    revision: int
    created_at: datetime
    updated_at: datetime
    deleted_at: datetime | None
    origin: Literal["studio", "upload"]
    style: str | None
    version_label: str | None
    product: VideoProduct


class VideoVersion(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    title: str
    version_label: str | None


class VideoDetail(VideoListItem):
    target_seconds: int | None
    # As outras versões do mesmo vídeo, com ganchos diferentes.
    versions: list[VideoVersion]
    spec: VideoSpec
    # Mídias citadas em spec, inclusive excluídas ou vencidas.
    media: list[MediaOut]
    issues: list[Issue]
    # O que impede gerar o vídeo agora.
    problems: list[str]


class UsedMedia(BaseModel):
    title: str
    license: str
    attribution: str | None


class JobVideo(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    origin: Literal["studio", "upload"]
    title: str


class RetentionUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    enabled: bool
    confirmed: bool = False


class KeepUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    keep: bool


class RetentionItem(BaseModel):
    id: uuid.UUID
    video: JobVideo
    product_name: str
    size_bytes: int
    published_at: datetime | None
    # Por que o arquivo fica, enquanto a publicação não terminou.
    reason: str | None
    keep: bool
    delete_on: datetime | None


class RemovedFile(BaseModel):
    id: uuid.UUID
    video: JobVideo
    removed_at: datetime


class Retention(BaseModel):
    enabled: bool
    enabled_at: datetime | None
    days: int
    items: list[RetentionItem]
    removed: list[RemovedFile]


class JobOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    video: JobVideo
    kind: JobKind
    status: JobStatus
    progress: int
    revision: int
    media: list[UsedMedia]
    error_message: str | None
    error_detail: str | None
    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None
    size_bytes: int | None
    sha256: str | None
    width: int | None
    height: int | None
    duration_ms: int | None
    has_sound: bool | None
    file_available: bool
    # Quem apagou o arquivo: a pessoa ou a limpeza automática.
    removal_reason: Literal["user", "retention"] | None
