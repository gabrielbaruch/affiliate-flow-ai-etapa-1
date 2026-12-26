"""central de publicação e agendamento

Acrescenta três tabelas e a data de validação das contas. A volta apaga os pedidos de
publicação, os seus passos e os registros no histórico, que a versão anterior não reconhece.
O que já foi publicado continua na rede.

Revision ID: 0011
Revises: 0010
"""

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision = "0011"
down_revision = "0010"
branch_labels = None
depends_on = None

HOLDING = "status NOT IN ('failed', 'missed', 'canceled')"


def _check(table: str, name: str, condition: str) -> sa.CheckConstraint:
    return sa.CheckConstraint(condition, name=op.f(f"ck_{table}_{name}"))


def _moment(name: str, *, nullable: bool = False, **options) -> sa.Column:
    return sa.Column(name, sa.DateTime(timezone=True), nullable=nullable, **options)


def _reference(table: str, column: str, target: str, **options) -> sa.ForeignKeyConstraint:
    return sa.ForeignKeyConstraint(
        [column], [f"{target}.id"], name=op.f(f"fk_{table}_{column}_{target}"), **options
    )


def upgrade() -> None:
    op.add_column("social_connections", _moment("validated_at", nullable=True))
    op.create_table(
        "publications",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("request_key", sa.Uuid(), nullable=False),
        sa.Column("post_id", sa.Uuid(), nullable=False),
        sa.Column("connection_id", sa.Uuid()),
        sa.Column("video_job_id", sa.Uuid(), nullable=False),
        sa.Column("actor_id", sa.Uuid()),
        sa.Column("network", sa.String(20), nullable=False),
        sa.Column("mode", sa.String(10), nullable=False),
        sa.Column("status", sa.String(15), nullable=False),
        sa.Column("scheduled", sa.Boolean(), nullable=False),
        _moment("due_at"),
        sa.Column("post_revision", sa.Integer(), nullable=False),
        sa.Column("account_name", sa.String(200)),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("link_url", sa.String(2048), nullable=False),
        sa.Column("options", postgresql.JSONB(), nullable=False),
        sa.Column("remote_id", sa.String(200)),
        sa.Column("media_id", sa.String(200)),
        sa.Column("permalink", sa.String(500)),
        sa.Column("message", sa.String(500)),
        sa.Column("source", sa.String(10)),
        _moment("heartbeat_at", nullable=True),
        _moment("next_check_at", nullable=True),
        sa.Column("checks", sa.Integer(), nullable=False, server_default="0"),
        _moment("created_at", server_default=sa.func.now()),
        _moment("sent_at", nullable=True),
        _moment("finished_at", nullable=True),
        _check("publications", "network_known", "network IN ('instagram', 'tiktok')"),
        _check("publications", "mode_known", "mode IN ('direct', 'draft', 'manual')"),
        _check(
            "publications",
            "status_known",
            "status IN ('waiting', 'sending', 'processing', 'publishing', 'uncertain', 'inbox',"
            " 'published', 'failed', 'missed', 'canceled')",
        ),
        _check(
            "publications", "manual_has_no_account", "(mode = 'manual') = (connection_id IS NULL)"
        ),
        _check(
            "publications", "only_instagram_schedules", "NOT scheduled OR network = 'instagram'"
        ),
        _check(
            "publications",
            "published_has_source",
            "(status = 'published') = (source IS NOT NULL) AND source IN ('platform', 'admin')",
        ),
        _check(
            "publications",
            "failure_explained",
            "status NOT IN ('failed', 'missed') OR message IS NOT NULL",
        ),
        _reference("publications", "post_id", "post_drafts"),
        _reference("publications", "connection_id", "social_connections"),
        _reference("publications", "video_job_id", "video_jobs"),
        _reference("publications", "actor_id", "admin_users", ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_publications")),
        sa.UniqueConstraint("request_key", name=op.f("uq_publications_request_key")),
    )
    op.create_index(op.f("ix_publications_post_id"), "publications", ["post_id"])
    op.create_index("ix_publications_status_due_at", "publications", ["status", "due_at"])
    op.create_index(
        "uq_publications_post_account",
        "publications",
        ["post_id", "connection_id"],
        unique=True,
        postgresql_nulls_not_distinct=True,
        postgresql_where=sa.text(HOLDING),
    )
    op.create_index(
        "uq_publications_video_account",
        "publications",
        ["video_job_id", "connection_id"],
        unique=True,
        postgresql_where=sa.text(HOLDING),
    )
    op.create_table(
        "publication_events",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=True), nullable=False),
        sa.Column("publication_id", sa.Uuid(), nullable=False),
        sa.Column("status", sa.String(15), nullable=False),
        sa.Column("message", sa.String(500)),
        _moment("created_at", server_default=sa.func.now()),
        _reference("publication_events", "publication_id", "publications"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_publication_events")),
    )
    op.create_index(
        op.f("ix_publication_events_publication_id"), "publication_events", ["publication_id"]
    )
    op.create_table(
        "integration_settings",
        sa.Column("network", sa.String(20), nullable=False),
        sa.Column("publishing_enabled", sa.Boolean(), nullable=False),
        sa.Column("scheduling_enabled", sa.Boolean(), nullable=False),
        _moment("updated_at", server_default=sa.func.now()),
        _check("integration_settings", "network_known", "network IN ('instagram', 'tiktok')"),
        _check(
            "integration_settings",
            "scheduling_needs_publishing",
            "NOT scheduling_enabled OR (publishing_enabled AND network = 'instagram')",
        ),
        sa.PrimaryKeyConstraint("network", name=op.f("pk_integration_settings")),
    )
    op.execute("REVOKE DELETE ON publications, integration_settings FROM affiliate_app")
    op.execute("REVOKE UPDATE, DELETE ON publication_events FROM affiliate_app")


def downgrade() -> None:
    op.execute("DELETE FROM change_events WHERE entity_type IN ('publication', 'integration')")
    op.drop_table("integration_settings")
    op.drop_table("publication_events")
    op.drop_table("publications")
    op.drop_column("social_connections", "validated_at")
