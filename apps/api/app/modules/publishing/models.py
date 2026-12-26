import uuid
from datetime import datetime

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Identity,
    Index,
    String,
    Text,
    Uuid,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.modules.posts.models import PostDraft

# Só estas situações liberam o rascunho e o vídeo para um novo pedido.
HOLDING = "status NOT IN ('failed', 'missed', 'canceled')"


class Publication(Base):
    """Um pedido de publicação confirmado pelo administrador, com uma cópia do que foi aprovado."""

    __tablename__ = "publications"
    __table_args__ = (
        CheckConstraint("network IN ('instagram', 'tiktok')", name="network_known"),
        CheckConstraint("mode IN ('direct', 'draft', 'manual')", name="mode_known"),
        CheckConstraint(
            "status IN ('waiting', 'sending', 'processing', 'publishing', 'uncertain', 'inbox',"
            " 'published', 'failed', 'missed', 'canceled')",
            name="status_known",
        ),
        CheckConstraint(
            "(mode = 'manual') = (connection_id IS NULL)", name="manual_has_no_account"
        ),
        CheckConstraint("NOT scheduled OR network = 'instagram'", name="only_instagram_schedules"),
        CheckConstraint(
            "(status = 'published') = (source IS NOT NULL) AND source IN ('platform', 'admin')",
            name="published_has_source",
        ),
        CheckConstraint(
            "status NOT IN ('failed', 'missed') OR message IS NOT NULL", name="failure_explained"
        ),
        # O banco impede a mesma publicação duas vezes, mesmo com dois pedidos ao mesmo tempo.
        Index(
            "uq_publications_post_account",
            "post_id",
            "connection_id",
            unique=True,
            postgresql_nulls_not_distinct=True,
            postgresql_where=text(HOLDING),
        ),
        Index(
            "uq_publications_video_account",
            "video_job_id",
            "connection_id",
            unique=True,
            postgresql_where=text(HOLDING),
        ),
        Index("ix_publications_status_due_at", "status", "due_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    # Vem da tela: repetir o mesmo pedido devolve o mesmo registro.
    request_key: Mapped[uuid.UUID] = mapped_column(Uuid, unique=True)
    post_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("post_drafts.id"), index=True)
    connection_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("social_connections.id"))
    video_job_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("video_jobs.id"))
    actor_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("admin_users.id", ondelete="SET NULL")
    )
    network: Mapped[str] = mapped_column(String(20))
    mode: Mapped[str] = mapped_column(String(10))
    status: Mapped[str] = mapped_column(String(15))
    scheduled: Mapped[bool]
    due_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    post_revision: Mapped[int]
    account_name: Mapped[str | None] = mapped_column(String(200))
    text: Mapped[str] = mapped_column(Text)
    link_url: Mapped[str] = mapped_column(String(2048))
    # Formato em schemas.PublishOptions.
    options: Mapped[dict] = mapped_column(JSONB)
    # Identificador do envio e, depois, da publicação na rede.
    remote_id: Mapped[str | None] = mapped_column(String(200))
    media_id: Mapped[str | None] = mapped_column(String(200))
    permalink: Mapped[str | None] = mapped_column(String(500))
    message: Mapped[str | None] = mapped_column(String(500))
    # Quem confirmou que está no ar: a rede ou o administrador.
    source: Mapped[str | None] = mapped_column(String(10))
    heartbeat_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    next_check_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    checks: Mapped[int] = mapped_column(default=0, server_default="0")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    post: Mapped[PostDraft] = relationship(lazy="raise", viewonly=True)
    events: Mapped[list["PublicationEvent"]] = relationship(
        order_by="PublicationEvent.id", lazy="raise", viewonly=True
    )


class PublicationEvent(Base):
    """Cada passo de um pedido, também das falhas. O papel da aplicação só acrescenta."""

    __tablename__ = "publication_events"

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    publication_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("publications.id"), index=True)
    status: Mapped[str] = mapped_column(String(15))
    message: Mapped[str | None] = mapped_column(String(500))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class IntegrationSetting(Base):
    """O que o administrador ligou em cada rede. Sem linha, está tudo desligado."""

    __tablename__ = "integration_settings"
    __table_args__ = (
        CheckConstraint("network IN ('instagram', 'tiktok')", name="network_known"),
        CheckConstraint(
            "NOT scheduling_enabled OR (publishing_enabled AND network = 'instagram')",
            name="scheduling_needs_publishing",
        ),
    )

    network: Mapped[str] = mapped_column(String(20), primary_key=True)
    publishing_enabled: Mapped[bool]
    scheduling_enabled: Mapped[bool]
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
