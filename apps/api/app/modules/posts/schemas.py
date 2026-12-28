import uuid
from datetime import datetime
from enum import StrEnum
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from app.core.types import CleanText, Name
from app.modules.affiliate_links.schemas import AffiliateLinkOut
from app.modules.content.claims import Issue
from app.modules.content.schemas import Hashtags
from app.modules.posts.networks import Network
from app.modules.video.schemas import JobOut, VideoProduct

# Folga sobre o limite das redes, para guardar o texto e avisar em vez de recusá-lo.
Caption = Annotated[CleanText, StringConstraints(max_length=4000)]
Revision = Annotated[int, Field(ge=1, le=1_000_000)]


class PostStatus(StrEnum):
    DRAFT = "draft"
    IN_REVIEW = "in_review"
    CHANGES_REQUESTED = "changes_requested"
    APPROVED = "approved"


class ReviewAction(StrEnum):
    SUBMIT = "submit"
    APPROVE = "approve"
    REQUEST_CHANGES = "request_changes"
    REOPEN = "reopen"


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class PostCreate(_Strict):
    """Cria um rascunho por rede, com o que já existe no produto."""

    product_id: uuid.UUID
    networks: Annotated[set[Network], Field(min_length=1)]
    content_id: uuid.UUID | None = None
    video_job_id: uuid.UUID | None = None
    link_id: uuid.UUID | None = None
    # Sem conteúdo escolhido, começa com uma legenda feita dos dados do produto.
    write_caption: bool = False
    # Confirma um segundo rascunho do mesmo vídeo na mesma rede.
    allow_repeated: bool = False


class PostUpdate(_Strict):
    base_revision: Revision
    title: Name
    video_job_id: uuid.UUID | None
    link_id: uuid.UUID | None
    caption: Caption
    hashtags: Hashtags
    claims_confirmed: bool = False


class ReviewRequest(_Strict):
    action: ReviewAction
    # A decisão vale para o texto que a pessoa leu, não para um salvo depois em outra aba.
    base_revision: Revision
    note: Annotated[CleanText, StringConstraints(max_length=1000)] = ""


class PostListItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    network: Network
    title: str
    status: PostStatus
    revision: int
    created_at: datetime
    updated_at: datetime
    deleted_at: datetime | None
    product: VideoProduct


class PostDetail(PostListItem):
    caption: str
    hashtags: list[str]
    content_id: uuid.UUID | None
    link: AffiliateLinkOut | None
    video_job: JobOut | None
    review_note: str | None
    approved_at: datetime | None
    # O texto como será colado na rede, e o tamanho contado do jeito das redes.
    text: str
    text_length: int
    max_text: int
    issues: list[Issue]
    # O que impede enviar para revisão, aprovar e exportar.
    problems: list[str]
    warnings: list[str]
