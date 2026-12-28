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
from app.modules.affiliate_links.models import AffiliateLink
from app.modules.categories.models import Category
from app.modules.media.models import MediaAsset, media_products


class Product(Base):
    __tablename__ = "products"
    __table_args__ = (
        CheckConstraint("platform IN ('shopee', 'mercado_livre')", name="platform_known"),
        CheckConstraint("price > 0", name="price_positive"),
        CheckConstraint("commission_percent BETWEEN 0 AND 100", name="commission_range"),
        CheckConstraint("rating BETWEEN 0 AND 5", name="rating_range"),
        Index(
            "uq_products_platform_external_id_active",
            "platform",
            "external_id",
            unique=True,
            postgresql_where=text("deleted_at IS NULL"),
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(200))
    platform: Mapped[str] = mapped_column(String(20))
    product_url: Mapped[str] = mapped_column(String(2048))
    # Identificador contido na URL; impede cadastrar o mesmo anúncio duas vezes.
    external_id: Mapped[str] = mapped_column(String(100))
    category_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("categories.id"), index=True)
    # Nulo quando ninguém informou. Nunca é estimado.
    price: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    # Nulo quando o usuário ainda não informou. Nunca é estimado.
    commission_percent: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    # Última vez em que o usuário informou ou confirmou preço e comissão; sem eles, o cadastro.
    values_checked_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    # Copiadas do anúncio pelo usuário. São os únicos atributos citados nos textos gerados.
    features: Mapped[list[str]] = mapped_column(JSONB, default=list, server_default="[]")
    # Dados do anúncio para consulta. Nulo quer dizer pendente de preenchimento.
    description: Mapped[str | None] = mapped_column(Text)
    seller: Mapped[str | None] = mapped_column(String(200))
    rating: Mapped[Decimal | None] = mapped_column(Numeric(3, 2))
    # Só o endereço. A imagem não é baixada; para usar, é preciso cadastrar em Mídia com licença.
    image_url: Mapped[str | None] = mapped_column(String(2048))
    # {"campo": {"source": origem em FieldSource, "checked_at": data}}
    field_checks: Mapped[dict] = mapped_column(JSONB, default=dict, server_default="{}")
    notes: Mapped[str | None] = mapped_column(Text)
    search_text: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    category: Mapped[Category | None] = relationship(lazy="raise", viewonly=True)
    links: Mapped[list[AffiliateLink]] = relationship(
        primaryjoin="and_(Product.id == AffiliateLink.product_id,"
        " AffiliateLink.deleted_at.is_(None))",
        order_by=AffiliateLink.created_at,
        lazy="raise",
        viewonly=True,
    )
    media: Mapped[list[MediaAsset]] = relationship(
        secondary=media_products,
        secondaryjoin="and_(MediaAsset.id == media_products.c.media_id,"
        " MediaAsset.deleted_at.is_(None))",
        order_by=MediaAsset.created_at,
        lazy="raise",
        viewonly=True,
    )
