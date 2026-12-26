import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, String, Uuid, func, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.modules.products.models import Product


class LinkConversion(Base):
    """Pedido de link de afiliado: do endereço original ao link trazido do portal oficial.

    Os endereços são cópias. O histórico continua certo se o produto ou o link mudar depois.
    """

    __tablename__ = "link_conversions"
    __table_args__ = (
        CheckConstraint("status IN ('open', 'completed', 'cancelled')", name="status_known"),
        CheckConstraint("platform IN ('shopee', 'mercado_livre')", name="platform_known"),
        CheckConstraint(
            "(status = 'completed') = (converted_url IS NOT NULL)", name="completed_has_url"
        ),
        CheckConstraint(
            "(converted_url IS NULL) = (link_id IS NULL)", name="link_follows_converted_url"
        ),
        CheckConstraint("(status = 'open') = (closed_at IS NULL)", name="closed_has_date"),
        Index(
            "uq_link_conversions_product_open",
            "product_id",
            unique=True,
            postgresql_where=text("status = 'open'"),
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    product_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("products.id"), index=True)
    platform: Mapped[str] = mapped_column(String(20))
    status: Mapped[str] = mapped_column(String(10), index=True)
    original_url: Mapped[str] = mapped_column(String(2048))
    external_id: Mapped[str] = mapped_column(String(100))
    converted_url: Mapped[str | None] = mapped_column(String(2048))
    link_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("affiliate_links.id"), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    product: Mapped[Product] = relationship(lazy="raise", viewonly=True)
