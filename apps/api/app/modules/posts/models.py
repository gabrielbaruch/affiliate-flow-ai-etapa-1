import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, String, Text, Uuid, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.modules.affiliate_links.models import AffiliateLink
from app.modules.products.models import Product
from app.modules.video.models import VideoJob


class PostDraft(Base):
    """O que será publicado, à mão ou por app/modules/publishing, depois de aprovado."""

    __tablename__ = "post_drafts"
    __table_args__ = (
        CheckConstraint("network IN ('tiktok', 'instagram')", name="network_known"),
        CheckConstraint(
            "status IN ('draft', 'in_review', 'changes_requested', 'approved')",
            name="status_known",
        ),
        CheckConstraint(
            "status <> 'approved' OR (approved_at IS NOT NULL AND approved_link_url IS NOT NULL)",
            name="approval_recorded",
        ),
        CheckConstraint(
            "status <> 'changes_requested' OR review_note IS NOT NULL", name="changes_explained"
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    product_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("products.id"), index=True)
    network: Mapped[str] = mapped_column(String(20))
    title: Mapped[str] = mapped_column(String(200))
    # O MP4 final escolhido. A tarefa não muda, então o vídeo aprovado também não.
    video_job_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("video_jobs.id"), index=True)
    link_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("affiliate_links.id"))
    # Conteúdo que deu origem à legenda. Mudar o conteúdo depois não muda o rascunho.
    content_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("contents.id"))
    caption: Mapped[str] = mapped_column(Text)
    hashtags: Mapped[list[str]] = mapped_column(JSONB)
    status: Mapped[str] = mapped_column(String(20))
    review_note: Mapped[str | None] = mapped_column(String(1000))
    revision: Mapped[int]
    claims_confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Endereço no momento da aprovação: se o link mudar, é preciso revisar de novo.
    approved_link_url: Mapped[str | None] = mapped_column(String(2048))
    search_text: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    product: Mapped[Product] = relationship(lazy="raise", viewonly=True)
    link: Mapped[AffiliateLink | None] = relationship(lazy="raise", viewonly=True)
    video_job: Mapped[VideoJob | None] = relationship(lazy="raise", viewonly=True)
