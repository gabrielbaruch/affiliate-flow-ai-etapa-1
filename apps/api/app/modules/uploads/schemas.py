import uuid
from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from app.core.types import CleanText
from app.modules.content.schemas import Hashtags
from app.modules.posts.networks import Network
from app.modules.posts.schemas import Caption, PostStatus
from app.modules.publishing.schemas import PublicationStatus
from app.modules.video.schemas import VideoProduct

UploadStatus = Literal["uploading", "queued", "processing", "ready", "failed"]
About = Annotated[CleanText, StringConstraints(max_length=300)]


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class UploadCreate(_Strict):
    filename: Annotated[CleanText, StringConstraints(min_length=1, max_length=255)]
    size_bytes: Annotated[int, Field(ge=1)]
    # Data de alteração do arquivo no aparelho, para reconhecer a retomada.
    modified: Annotated[int, Field(ge=0)] = 0
    rights_confirmed: bool = False


class ProductChoice(_Strict):
    product_id: uuid.UUID


class DescriptionRequest(_Strict):
    about: About = ""
    # Cada pedido usa outro gancho.
    variant: Annotated[int, Field(ge=0, le=1000)] = 0


class PrepareRequest(_Strict):
    networks: Annotated[set[Network], Field(min_length=1)]
    caption: Caption
    hashtags: Hashtags
    link_id: uuid.UUID | None = None
    allow_repeated: bool = False


class Measures(BaseModel):
    size_bytes: int
    sha256: str
    width: int
    height: int
    duration_ms: int
    has_sound: bool


class UploadPublication(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    status: PublicationStatus
    scheduled: bool
    due_at: datetime
    source: Literal["platform", "admin"] | None
    message: str | None
    permalink: str | None


class UploadPost(BaseModel):
    id: uuid.UUID
    network: Network
    status: PostStatus
    # A mais recente. Vazio enquanto nada foi pedido à rede.
    publication: UploadPublication | None


class UploadOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    title: str
    filename: str
    size_bytes: int
    received_bytes: int
    status: UploadStatus
    progress: int
    error_message: str | None
    error_detail: str | None
    converted: bool | None
    result: Measures | None
    about: str
    caption: str
    hashtags: list[str]
    product: VideoProduct | None
    created_at: datetime
    deleted_at: datetime | None
    file_available: bool
    # Outro envio do mesmo arquivo, para não publicar o mesmo vídeo duas vezes sem perceber.
    same_as: uuid.UUID | None
    posts: list[UploadPost]


class Description(BaseModel):
    caption: str
    hashtags: list[str]
