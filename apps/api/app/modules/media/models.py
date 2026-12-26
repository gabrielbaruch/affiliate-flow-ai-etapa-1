import uuid
from datetime import date, datetime

from sqlalchemy import (
    CheckConstraint,
    Column,
    Date,
    DateTime,
    ForeignKey,
    LargeBinary,
    String,
    Table,
    Text,
    Uuid,
    func,
    select,
)
from sqlalchemy.orm import Mapped, column_property, mapped_column, relationship

from app.core.clock import today
from app.core.database import Base

media_products = Table(
    "media_products",
    Base.metadata,
    Column("media_id", Uuid, ForeignKey("media_assets.id"), primary_key=True),
    Column("product_id", Uuid, ForeignKey("products.id"), primary_key=True, index=True),
)


class LicenseProof(Base):
    """Comprovante imutável: o papel da aplicação não tem UPDATE nem DELETE nesta tabela."""

    __tablename__ = "media_license_proofs"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    media_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("media_assets.id"), index=True)
    content_type: Mapped[str] = mapped_column(String(30))
    size_bytes: Mapped[int]
    content: Mapped[bytes] = mapped_column(LargeBinary, deferred=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class MediaAsset(Base):
    __tablename__ = "media_assets"
    __table_args__ = (
        CheckConstraint("kind IN ('image', 'video', 'audio')", name="kind_known"),
        CheckConstraint(
            "license <> 'cc_by' OR attribution IS NOT NULL", name="cc_by_needs_attribution"
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    title: Mapped[str] = mapped_column(String(200))
    # Descoberto pelo conteúdo do arquivo, não pelo nome.
    kind: Mapped[str] = mapped_column(String(10))
    content_type: Mapped[str] = mapped_column(String(30))
    size_bytes: Mapped[int]
    width: Mapped[int | None]
    height: Mapped[int | None]
    origin: Mapped[str] = mapped_column(String(40))
    source_url: Mapped[str | None] = mapped_column(String(2048))
    license: Mapped[str] = mapped_column(String(40))
    license_note: Mapped[str | None] = mapped_column(String(300))
    attribution: Mapped[str | None] = mapped_column(String(300))
    license_expires_on: Mapped[date | None] = mapped_column(Date)
    # Última vez em que o usuário declarou ter o direito de uso.
    rights_confirmed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    search_text: Mapped[str] = mapped_column(Text)
    # deferred: listar a biblioteca não carrega os arquivos.
    content: Mapped[bytes] = mapped_column(LargeBinary, deferred=True)
    thumbnail: Mapped[bytes | None] = mapped_column(LargeBinary, deferred=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    # Áudio e vídeo. Vazio só nos enviados antes da Etapa 4, até o primeiro uso em um vídeo.
    duration_ms: Mapped[int | None]

    products: Mapped[list["Product"]] = relationship(  # noqa: F821
        secondary=media_products,
        secondaryjoin="and_(Product.id == media_products.c.product_id,"
        " Product.deleted_at.is_(None))",
        order_by="Product.name",
        lazy="raise",
        viewonly=True,
    )

    @property
    def license_expired(self) -> bool:
        return self.license_expires_on is not None and self.license_expires_on < today()

    @property
    def license_proven(self) -> bool:
        """Obra própria vale pela declaração do titular; as demais exigem o documento.

        O comprovante precisa ser posterior à última mudança de origem ou licença.
        """
        if self.license_expired:
            return False
        if self.origin == "own" and self.license == "own_rights":
            return True
        return self.proof_sent_at is not None and self.proof_sent_at >= self.rights_confirmed_at


MediaAsset.proof_sent_at = column_property(
    select(func.max(LicenseProof.created_at))
    .where(LicenseProof.media_id == MediaAsset.id)
    .correlate_except(LicenseProof)
    .scalar_subquery()
)
