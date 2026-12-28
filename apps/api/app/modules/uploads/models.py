import uuid
from datetime import datetime

from sqlalchemy import BigInteger, CheckConstraint, DateTime, ForeignKey, String, Text, Uuid, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.modules.products.models import Product


class UploadedVideo(Base):
    """Vídeo pronto enviado pela pessoa. Só vira Video quando tem produto.

    O Video e a tarefa criados a partir dele usam este mesmo identificador, por isso o arquivo
    não muda de lugar ao ser associado.
    """

    __tablename__ = "uploaded_videos"
    __table_args__ = (
        CheckConstraint(
            "status IN ('uploading', 'queued', 'processing', 'ready', 'failed')",
            name="status_known",
        ),
        CheckConstraint("received_bytes BETWEEN 0 AND size_bytes", name="received_within_size"),
        CheckConstraint(
            "status <> 'failed' OR error_message IS NOT NULL", name="failure_explained"
        ),
        CheckConstraint(
            "video_id IS NULL OR (video_id = id AND product_id IS NOT NULL AND status = 'ready')",
            name="video_needs_product",
        ),
        CheckConstraint("status <> 'ready' OR result IS NOT NULL", name="ready_has_result"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    filename: Mapped[str] = mapped_column(String(255))
    title: Mapped[str] = mapped_column(String(200))
    # Nome, tamanho e data do arquivo no aparelho: reconhece o envio que ficou pela metade.
    fingerprint: Mapped[str] = mapped_column(String(64))
    size_bytes: Mapped[int] = mapped_column(BigInteger)
    received_bytes: Mapped[int] = mapped_column(BigInteger)
    content_type: Mapped[str | None] = mapped_column(String(30))
    status: Mapped[str] = mapped_column(String(10))
    progress: Mapped[int]
    error_message: Mapped[str | None] = mapped_column(String(500))
    error_detail: Mapped[str | None] = mapped_column(Text)
    source_sha256: Mapped[str | None] = mapped_column(String(64))
    converted: Mapped[bool | None]
    # Medidas do MP4 pronto, em schemas.Measures.
    result: Mapped[dict | None] = mapped_column(JSONB)
    # O que a pessoa disse que aparece no vídeo: o sistema não assiste.
    about: Mapped[str] = mapped_column(Text)
    caption: Mapped[str] = mapped_column(Text)
    hashtags: Mapped[list] = mapped_column(JSONB)
    product_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("products.id"))
    video_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("videos.id"))
    actor_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("admin_users.id", ondelete="SET NULL")
    )
    rights_confirmed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    heartbeat_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), index=True
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    product: Mapped[Product | None] = relationship(lazy="raise", viewonly=True)
