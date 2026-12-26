import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Numeric,
    String,
    Uuid,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.modules.products.models import Product
from app.modules.video.models import Video


class MetricImport(Base):
    """Uma importação confirmada. A prévia não é gravada."""

    __tablename__ = "metric_imports"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    filename: Mapped[str] = mapped_column(String(200))
    sha256: Mapped[str] = mapped_column(String(64), index=True)
    created_count: Mapped[int]
    # Linhas do arquivo que ficaram de fora: repetidas, em conflito ou com erro.
    skipped_count: Mapped[int]
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    undone_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class MetricEntry(Base):
    """Números de um dia, lidos pelo usuário em uma origem. Nulo quer dizer não informado."""

    __tablename__ = "metric_entries"
    __table_args__ = (
        CheckConstraint(
            "source IN ('tiktok', 'instagram', 'shopee', 'mercado_livre', 'other')",
            name="source_known",
        ),
        CheckConstraint(
            "num_nonnulls(views, clicks, sales, commission) > 0", name="some_metric_informed"
        ),
        CheckConstraint(
            "views >= 0 AND clicks >= 0 AND sales >= 0 AND commission >= 0", name="not_negative"
        ),
        CheckConstraint("video_id IS NULL OR product_id IS NOT NULL", name="video_has_product"),
        # Venda ou comissão só se liga a um produto ou vídeo com a evidência registrada.
        CheckConstraint(
            "(coalesce(sales, 0) = 0 AND coalesce(commission, 0) = 0)"
            " OR product_id IS NULL OR evidence IS NOT NULL",
            name="attribution_has_evidence",
        ),
        Index(
            "uq_metric_entries_active",
            "occurred_on",
            "source",
            "product_id",
            "video_id",
            "evidence_key",
            unique=True,
            postgresql_nulls_not_distinct=True,
            postgresql_where=text("deleted_at IS NULL"),
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    occurred_on: Mapped[date] = mapped_column(Date, index=True)
    source: Mapped[str] = mapped_column(String(20))
    product_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("products.id"), index=True)
    video_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("videos.id"), index=True)
    views: Mapped[int | None] = mapped_column(BigInteger)
    clicks: Mapped[int | None] = mapped_column(BigInteger)
    sales: Mapped[int | None] = mapped_column(BigInteger)
    commission: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    evidence: Mapped[str | None] = mapped_column(String(300))
    # Evidência sem acentos nem maiúsculas, para reconhecer o mesmo registro.
    evidence_key: Mapped[str] = mapped_column(String(600))
    import_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("metric_imports.id"), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    product: Mapped[Product | None] = relationship(lazy="raise", viewonly=True)
    video: Mapped[Video | None] = relationship(lazy="raise", viewonly=True)
