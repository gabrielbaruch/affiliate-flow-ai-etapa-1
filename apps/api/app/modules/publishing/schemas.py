import re
import uuid
from datetime import datetime
from typing import Annotated, Literal

from pydantic import AfterValidator, AwareDatetime, BaseModel, ConfigDict, StringConstraints

from app.modules.posts.networks import Network
from app.modules.posts.schemas import Revision
from app.modules.video.schemas import VideoProduct

PublicationStatus = Literal[
    "waiting",
    "sending",
    "processing",
    "publishing",
    "uncertain",
    "inbox",
    "published",
    "failed",
    "missed",
    "canceled",
]
Mode = Literal["direct", "draft", "manual"]
PERMALINK = re.compile(r"https://([a-z0-9-]+\.)*(instagram|tiktok)\.com/\S*")


def _permalink(value: str) -> str:
    if value and not PERMALINK.fullmatch(value):
        raise ValueError("Use o endereço https da publicação no Instagram ou no TikTok.")
    return value


Permalink = Annotated[
    str,
    StringConstraints(strip_whitespace=True, max_length=500),
    AfterValidator(_permalink),
]


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class PublishOptions(_Strict):
    # Instagram
    share_to_feed: bool = True
    # TikTok, só na publicação direta. Nada vem marcado: a escolha é de quem publica.
    privacy_level: Annotated[str, StringConstraints(max_length=50)] | None = None
    allow_comment: bool = False
    allow_duet: bool = False
    allow_stitch: bool = False
    own_brand: bool = False
    branded: bool = False


class PublicationCreate(_Strict):
    # Criada pela tela ao abrir: clicar duas vezes não gera dois pedidos.
    request_key: uuid.UUID
    post_id: uuid.UUID
    base_revision: Revision
    connection_id: uuid.UUID
    mode: Literal["direct", "draft"]
    scheduled_for: AwareDatetime | None = None
    options: PublishOptions = PublishOptions()
    confirmed: Literal[True]


class ManualPublication(_Strict):
    request_key: uuid.UUID
    post_id: uuid.UUID
    base_revision: Revision
    url: Permalink = ""


class Resolution(_Strict):
    """O que o administrador viu na rede, quando ela não respondeu."""

    published: bool
    url: Permalink = ""


class SettingUpdate(_Strict):
    publishing_enabled: bool
    scheduling_enabled: bool


class AccountOut(BaseModel):
    id: uuid.UUID
    name: str
    state: str
    validated: bool
    # Vazio: a conta não recebe vídeo agora; "problem" diz por quê.
    modes: list[Mode]
    problem: str | None


class NetworkSetting(BaseModel):
    network: Network
    label: str
    publishing_enabled: bool
    scheduling_enabled: bool
    can_schedule: bool
    # Por que não dá para ligar.
    publishing_blocked: str | None
    scheduling_blocked: str | None
    accounts: list[AccountOut]


class Central(BaseModel):
    publisher_alive: bool
    networks: list[NetworkSetting]


class ReadyPost(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    network: Network
    title: str
    revision: int
    caption: str
    hashtags: list[str]
    link_url: str
    video_job_id: uuid.UUID
    product: VideoProduct


class CreatorOut(BaseModel):
    name: str
    privacy_levels: dict[str, str]
    comment_allowed: bool
    duet_allowed: bool
    stitch_allowed: bool
    max_seconds: int


class PublicationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    post_id: uuid.UUID
    title: str
    product: VideoProduct
    network: Network
    mode: Mode
    status: PublicationStatus
    scheduled: bool
    due_at: datetime
    account_name: str | None
    text: str
    link_url: str
    video_job_id: uuid.UUID
    media_id: str | None
    permalink: str | None
    message: str | None
    source: Literal["platform", "admin"] | None
    created_at: datetime
    finished_at: datetime | None
    can_cancel: bool
    can_check: bool
    can_resolve: bool
    # Falta o administrador dizer que viu a publicação na rede.
    can_validate: bool


class EventOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    status: PublicationStatus
    message: str | None
    created_at: datetime


class PublicationDetail(PublicationOut):
    events: list[EventOut]
