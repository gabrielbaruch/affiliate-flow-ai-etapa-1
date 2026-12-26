import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Numeric,
    String,
    Text,
    Uuid,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.modules.categories.models import Category
from app.modules.products.models import Product


class ImportBatch(Base):
    """Uma importação confirmada. A prévia não é gravada."""

    __tablename__ = "import_batches"
    __table_args__ = (CheckConstraint("source IN ('urls', 'csv')", name="source_known"),)

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    source: Mapped[str] = mapped_column(String(10))
    label: Mapped[str] = mapped_column(String(200))
    created_count: Mapped[int]
    # Linhas que ficaram de fora: repetidas ou com erro.
    skipped_count: Mapped[int]
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    undone_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class ImportItem(Base):
    """Um endereço importado, na fila até virar produto. Nulo quer dizer pendente."""

    __tablename__ = "import_items"
    __table_args__ = (
        CheckConstraint("status IN ('pending', 'completed', 'discarded')", name="status_known"),
        CheckConstraint("platform IN ('shopee', 'mercado_livre')", name="platform_known"),
        CheckConstraint("num_nonnulls(product_url, affiliate_url) > 0", name="has_url"),
        CheckConstraint(
            "(product_url IS NULL) = (external_id IS NULL)", name="external_id_follows_url"
        ),
        CheckConstraint("status <> 'completed' OR product_id IS NOT NULL", name="completed_linked"),
        CheckConstraint("price > 0", name="price_positive"),
        CheckConstraint("commission_percent BETWEEN 0 AND 100", name="commission_range"),
        CheckConstraint("rating BETWEEN 0 AND 5", name="rating_range"),
        # O mesmo anúncio ou link não entra duas vezes na fila.
        Index(
            "uq_import_items_external_id_pending",
            "platform",
            "external_id",
            unique=True,
            postgresql_where=text("status = 'pending' AND product_id IS NULL"),
        ),
        Index(
            "uq_import_items_affiliate_url_pending",
            "affiliate_url",
            unique=True,
            postgresql_where=text("status = 'pending'"),
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    batch_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("import_batches.id"), index=True)
    line: Mapped[int]
    status: Mapped[str] = mapped_column(String(10), index=True)
    platform: Mapped[str] = mapped_column(String(20))
    product_url: Mapped[str | None] = mapped_column(String(2048))
    external_id: Mapped[str | None] = mapped_column(String(100))
    affiliate_url: Mapped[str | None] = mapped_column(String(2048))
    # Enquanto pendente: produto que já existe e só vai receber o link. Depois: o resultado.
    product_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("products.id"), index=True)

    name: Mapped[str | None] = mapped_column(String(200))
    description: Mapped[str | None] = mapped_column(Text)
    price: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    image_url: Mapped[str | None] = mapped_column(String(2048))
    category_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("categories.id"))
    seller: Mapped[str | None] = mapped_column(String(200))
    rating: Mapped[Decimal | None] = mapped_column(Numeric(3, 2))
    commission_percent: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    # Mesmo formato de products.field_checks.
    field_checks: Mapped[dict] = mapped_column(JSONB, default=dict, server_default="{}")

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    batch: Mapped[ImportBatch] = relationship(lazy="raise", viewonly=True)
    product: Mapped[Product | None] = relationship(lazy="raise", viewonly=True)
    category: Mapped[Category | None] = relationship(lazy="raise", viewonly=True)
