"""conexões oficiais com redes sociais

Só acrescenta duas tabelas. A volta apaga as contas conectadas e os seus registros no
histórico, que a versão anterior não reconhece. Antes de voltar, desconecte as contas no
painel: apagar a tabela não revoga o acesso na rede.

Revision ID: 0010
Revises: 0009
"""

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision = "0010"
down_revision = "0009"
branch_labels = None
depends_on = None


def _check(table: str, name: str, condition: str) -> sa.CheckConstraint:
    return sa.CheckConstraint(condition, name=op.f(f"ck_{table}_{name}"))


def _moment(name: str, *, nullable: bool = False, **options) -> sa.Column:
    return sa.Column(name, sa.DateTime(timezone=True), nullable=nullable, **options)


def upgrade() -> None:
    op.create_table(
        "social_connections",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("network", sa.String(20), nullable=False),
        sa.Column("external_id", sa.String(100), nullable=False),
        sa.Column("grantor_id", sa.String(100), nullable=False),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("status", sa.String(15), nullable=False),
        sa.Column("scopes", postgresql.JSONB(), nullable=False),
        sa.Column("access_token", sa.Text()),
        sa.Column("refresh_token", sa.Text()),
        _moment("access_expires_at", nullable=True),
        _moment("expires_at", nullable=True),
        _moment("connected_at"),
        _moment("checked_at"),
        _check("social_connections", "network_known", "network IN ('instagram', 'tiktok')"),
        _check(
            "social_connections",
            "status_known",
            "status IN ('active', 'revoked', 'disconnected')",
        ),
        _check(
            "social_connections",
            "only_active_has_tokens",
            "(status = 'active') = (access_token IS NOT NULL)"
            " AND (status = 'active' OR refresh_token IS NULL)",
        ),
        _check(
            "social_connections",
            "tokens_encrypted",
            "access_token LIKE 'v1.%' AND refresh_token LIKE 'v1.%'",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_social_connections")),
        sa.UniqueConstraint("network", "external_id", name=op.f("uq_social_connections_network")),
    )
    op.create_table(
        "oauth_attempts",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("network", sa.String(20), nullable=False),
        sa.Column("actor_id", sa.Uuid(), nullable=False),
        sa.Column("state_hash", sa.String(64), nullable=False),
        sa.Column("browser_hash", sa.String(64), nullable=False),
        sa.Column("code_verifier", sa.Text()),
        sa.Column("status", sa.String(15), nullable=False),
        sa.Column("message", sa.String(500)),
        _moment("created_at", server_default=sa.func.now()),
        _moment("expires_at"),
        _moment("finished_at", nullable=True),
        _check("oauth_attempts", "network_known", "network IN ('instagram', 'tiktok')"),
        _check(
            "oauth_attempts",
            "status_known",
            "status IN ('pending', 'succeeded', 'cancelled', 'failed')",
        ),
        _check("oauth_attempts", "verifier_erased", "status = 'pending' OR code_verifier IS NULL"),
        sa.ForeignKeyConstraint(
            ["actor_id"],
            ["admin_users.id"],
            name=op.f("fk_oauth_attempts_actor_id_admin_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_oauth_attempts")),
        sa.UniqueConstraint("state_hash", name=op.f("uq_oauth_attempts_state_hash")),
    )
    for column in ("network", "created_at"):
        op.create_index(op.f(f"ix_oauth_attempts_{column}"), "oauth_attempts", [column])
    op.execute("REVOKE DELETE ON social_connections, oauth_attempts FROM affiliate_app")


def downgrade() -> None:
    op.execute("DELETE FROM change_events WHERE entity_type = 'connection'")
    op.drop_table("oauth_attempts")
    op.drop_table("social_connections")
