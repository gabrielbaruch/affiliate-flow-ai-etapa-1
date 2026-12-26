import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, String, Text, UniqueConstraint, Uuid
from sqlalchemy import func as sql
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class SocialConnection(Base):
    """Conta de rede social. Os acessos ficam cifrados e somem ao desconectar."""

    __tablename__ = "social_connections"
    __table_args__ = (
        UniqueConstraint("network", "external_id"),
        CheckConstraint("network IN ('instagram', 'tiktok')", name="network_known"),
        CheckConstraint("status IN ('active', 'revoked', 'disconnected')", name="status_known"),
        CheckConstraint(
            "(status = 'active') = (access_token IS NOT NULL)"
            " AND (status = 'active' OR refresh_token IS NULL)",
            name="only_active_has_tokens",
        ),
        CheckConstraint(
            "access_token LIKE 'v1.%' AND refresh_token LIKE 'v1.%'", name="tokens_encrypted"
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    network: Mapped[str] = mapped_column(String(20))
    external_id: Mapped[str] = mapped_column(String(100))
    grantor_id: Mapped[str] = mapped_column(String(100))
    name: Mapped[str] = mapped_column(String(200))
    status: Mapped[str] = mapped_column(String(15))
    scopes: Mapped[list[str]] = mapped_column(JSONB)
    access_token: Mapped[str | None] = mapped_column(Text)
    refresh_token: Mapped[str | None] = mapped_column(Text)
    access_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    connected_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    checked_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    # Quando o administrador viu na rede uma publicação feita por aqui. Libera o agendamento.
    validated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class OAuthAttempt(Base):
    """Ida ao login da rede. O código de volta vale uma vez, por pouco tempo e em um navegador."""

    __tablename__ = "oauth_attempts"
    __table_args__ = (
        CheckConstraint("network IN ('instagram', 'tiktok')", name="network_known"),
        CheckConstraint(
            "status IN ('pending', 'succeeded', 'cancelled', 'failed')", name="status_known"
        ),
        CheckConstraint("status = 'pending' OR code_verifier IS NULL", name="verifier_erased"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    network: Mapped[str] = mapped_column(String(20), index=True)
    actor_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("admin_users.id", ondelete="CASCADE"))
    # Só os resumos: quem lê o banco não consegue completar um login em andamento.
    state_hash: Mapped[str] = mapped_column(String(64), unique=True)
    browser_hash: Mapped[str] = mapped_column(String(64))
    code_verifier: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(15))
    message: Mapped[str | None] = mapped_column(String(500))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=sql.now(), index=True
    )
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
