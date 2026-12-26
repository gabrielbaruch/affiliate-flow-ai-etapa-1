import uuid
from datetime import datetime

from sqlalchemy import BigInteger, DateTime, ForeignKey, Identity, Index, String, Uuid, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class ChangeEvent(Base):
    """Registro imutável: o papel da aplicação não tem UPDATE nem DELETE nesta tabela."""

    __tablename__ = "change_events"
    __table_args__ = (Index("ix_change_events_product_id_id", "product_id", "id"),)

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    entity_type: Mapped[str] = mapped_column(String(20))
    entity_id: Mapped[uuid.UUID] = mapped_column(Uuid)
    entity_label: Mapped[str] = mapped_column(String(200))
    product_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("products.id"))
    action: Mapped[str] = mapped_column(String(20))
    # {"campo": {"from": valor anterior, "to": valor novo}}
    changes: Mapped[dict] = mapped_column(JSONB)
    actor_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("admin_users.id", ondelete="SET NULL")
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
