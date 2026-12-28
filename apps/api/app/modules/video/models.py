import uuid
from datetime import datetime

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    String,
    Text,
    Uuid,
    false,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.modules.products.models import Product


class Video(Base):
    __tablename__ = "videos"
    __table_args__ = (CheckConstraint("origin IN ('studio', 'upload')", name="origin_known"),)

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    product_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("products.id"), index=True)
    # Conteúdo que deu origem às cenas. Mudar o conteúdo depois não muda o vídeo.
    content_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("contents.id"))
    title: Mapped[str] = mapped_column(String(200))
    # studio: montado aqui. upload: arquivo pronto, sem cenas (modules/uploads).
    origin: Mapped[str] = mapped_column(String(10), server_default="studio")
    # Formato em schemas.VideoSpec. Vazio nos vídeos enviados prontos.
    spec: Mapped[dict] = mapped_column(JSONB)
    revision: Mapped[int]
    claims_confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    search_text: Mapped[str] = mapped_column(Text)
    # Estúdio: estilo, dados informados na criação e versões do mesmo vídeo.
    style: Mapped[str | None] = mapped_column(String(20))
    studio: Mapped[dict | None] = mapped_column(JSONB)
    version_group: Mapped[uuid.UUID | None] = mapped_column(Uuid, index=True)
    version_label: Mapped[str | None] = mapped_column(String(3))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    product: Mapped[Product] = relationship(lazy="raise", viewonly=True)


class VideoJob(Base):
    """Uma tentativa de gerar a prévia ou o MP4. O registro permanece, também das falhas."""

    __tablename__ = "video_jobs"
    __table_args__ = (
        CheckConstraint("kind IN ('preview', 'export')", name="kind_known"),
        CheckConstraint(
            "status IN ('queued', 'running', 'succeeded', 'failed', 'canceled')",
            name="status_known",
        ),
        CheckConstraint(
            "status <> 'failed' OR error_message IS NOT NULL", name="failure_explained"
        ),
        CheckConstraint("removal_reason IN ('user', 'retention')", name="removal_reason_known"),
        Index("ix_video_jobs_video_id_created_at", "video_id", "created_at"),
        Index(
            "uq_video_jobs_active",
            "video_id",
            "kind",
            unique=True,
            postgresql_where=text("status IN ('queued', 'running')"),
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    video_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("videos.id"))
    kind: Mapped[str] = mapped_column(String(10))
    status: Mapped[str] = mapped_column(String(10))
    progress: Mapped[int]
    # Cópia do que foi pedido: editar o vídeo depois não altera esta tarefa.
    revision: Mapped[int]
    spec: Mapped[dict] = mapped_column(JSONB)
    # Mídias usadas, com licença e crédito no momento do pedido.
    media: Mapped[list] = mapped_column(JSONB)
    error_message: Mapped[str | None] = mapped_column(String(500))
    error_detail: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Último sinal de vida: envio à fila ou avanço do worker.
    heartbeat_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    size_bytes: Mapped[int | None]
    sha256: Mapped[str | None] = mapped_column(String(64))
    width: Mapped[int | None]
    height: Mapped[int | None]
    duration_ms: Mapped[int | None]
    has_sound: Mapped[bool | None]
    # [texto, início, fim] de cada legenda, medidos na voz. Vazio nos vídeos sem voz.
    captions: Mapped[list | None] = mapped_column(JSONB)
    file_removed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    removal_reason: Mapped[str | None] = mapped_column(String(10))
    # A pessoa pediu para a limpeza automática não apagar este arquivo.
    keep_file: Mapped[bool] = mapped_column(server_default=false())

    video: Mapped[Video] = relationship(lazy="raise", viewonly=True)


class RetentionSetting(Base):
    """Uma linha só. Sem ela, a limpeza automática está desligada."""

    __tablename__ = "retention_settings"
    __table_args__ = (
        CheckConstraint("id = 1", name="single_row"),
        CheckConstraint("enabled = (enabled_at IS NOT NULL)", name="enabled_has_date"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=False)
    enabled: Mapped[bool]
    enabled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
