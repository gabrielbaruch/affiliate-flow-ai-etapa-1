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
from app.modules.video.templates import TEMPLATES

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


TemplateKey = Annotated[str, AfterValidator(_known_template)]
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


class VideoSpec(BaseModel):
    model_config = ConfigDict(extra="forbid")

    template: TemplateKey
    disclosure: bool = True
    scenes: Annotated[list[Scene], Field(min_length=1, max_length=MAX_SCENES)]
    narration_id: uuid.UUID | None = None
    narration_volume: Percent = 100
    soundtrack_id: uuid.UUID | None = None
    soundtrack_volume: Percent = 20

    @model_validator(mode="after")
    def _limit_duration(self) -> "VideoSpec":
        if self.seconds > MAX_SECONDS:
            raise ValueError("As cenas passam de 3 minutos no total.")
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
    product: VideoProduct


class VideoDetail(VideoListItem):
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
    title: str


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
