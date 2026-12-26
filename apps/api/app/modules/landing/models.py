import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, String, Text, Uuid, func, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.modules.affiliate_links.models import AffiliateLink
from app.modules.media.models import MediaAsset
from app.modules.products.models import Product

# Existe uma página só; a restrição no banco impede uma segunda linha.
LANDING_ID = uuid.UUID(int=1)


class LandingPage(Base):
    __tablename__ = "landing_pages"
    __table_args__ = (CheckConstraint(text(f"id = '{LANDING_ID}'"), name="single_page"),)

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True)
    title: Mapped[str] = mapped_column(String(80))
    intro: Mapped[str] = mapped_column(String(400))
    published: Mapped[bool]
    claims_confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class LandingItem(Base):
    __tablename__ = "landing_items"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    product_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("products.id"), unique=True)
    link_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("affiliate_links.id"))
    media_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("media_assets.id"))
    description: Mapped[str] = mapped_column(Text)
    show_price: Mapped[bool]
    visible: Mapped[bool]
    position: Mapped[int]
    claims_confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    product: Mapped[Product] = relationship(lazy="raise", viewonly=True)
    link: Mapped[AffiliateLink | None] = relationship(lazy="raise", viewonly=True)
    media: Mapped[MediaAsset | None] = relationship(lazy="raise", viewonly=True)
