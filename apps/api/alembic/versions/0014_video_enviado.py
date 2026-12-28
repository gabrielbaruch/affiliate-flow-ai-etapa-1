"""vídeo enviado pronto e limpeza automática

Só acrescenta: a tabela dos vídeos enviados, a origem do vídeo, as marcas de limpeza das
tarefas e a chave da limpeza automática, que começa desligada.

A volta só é possível sem vídeos enviados: a versão anterior não sabe mostrá-los, e os
rascunhos ligados a eles deixariam de abrir. Com algum deles, ela para antes de mudar
qualquer coisa e diz quantos são.

Revision ID: 0014
Revises: 0013
"""

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision = "0014"
down_revision = "0013"
branch_labels = None
depends_on = None


def _check(table: str, name: str, condition: str) -> sa.CheckConstraint:
    return sa.CheckConstraint(condition, name=op.f(f"ck_{table}_{name}"))


def _moment(name: str, *, nullable: bool = False, **options) -> sa.Column:
    return sa.Column(name, sa.DateTime(timezone=True), nullable=nullable, **options)


def _reference(column: str, target: str, **options) -> sa.ForeignKeyConstraint:
    name = op.f(f"fk_uploaded_videos_{column}_{target}")
    return sa.ForeignKeyConstraint([column], [f"{target}.id"], name=name, **options)


def upgrade() -> None:
    op.add_column(
        "videos", sa.Column("origin", sa.String(10), nullable=False, server_default="studio")
    )
    op.create_check_constraint(
        op.f("ck_videos_origin_known"), "videos", "origin IN ('studio', 'upload')"
    )
    op.add_column(
        "video_jobs",
        sa.Column("keep_file", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.add_column("video_jobs", sa.Column("removal_reason", sa.String(10)))
    op.create_check_constraint(
        op.f("ck_video_jobs_removal_reason_known"),
        "video_jobs",
        "removal_reason IN ('user', 'retention')",
    )
    op.create_table(
        "uploaded_videos",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("filename", sa.String(255), nullable=False),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("fingerprint", sa.String(64), nullable=False),
        sa.Column("size_bytes", sa.BigInteger(), nullable=False),
        sa.Column("received_bytes", sa.BigInteger(), nullable=False),
        sa.Column("content_type", sa.String(30)),
        sa.Column("status", sa.String(10), nullable=False),
        sa.Column("progress", sa.Integer(), nullable=False),
        sa.Column("error_message", sa.String(500)),
        sa.Column("error_detail", sa.Text()),
        sa.Column("source_sha256", sa.String(64)),
        sa.Column("converted", sa.Boolean()),
        sa.Column("result", postgresql.JSONB()),
        sa.Column("about", sa.Text(), nullable=False),
        sa.Column("caption", sa.Text(), nullable=False),
        sa.Column("hashtags", postgresql.JSONB(), nullable=False),
        sa.Column("product_id", sa.Uuid()),
        sa.Column("video_id", sa.Uuid()),
        sa.Column("actor_id", sa.Uuid()),
        _moment("rights_confirmed_at"),
        _moment("heartbeat_at", server_default=sa.func.now()),
        _moment("created_at", server_default=sa.func.now()),
        _moment("updated_at", server_default=sa.func.now()),
        _moment("deleted_at", nullable=True),
        _check(
            "uploaded_videos",
            "status_known",
            "status IN ('uploading', 'queued', 'processing', 'ready', 'failed')",
        ),
        _check(
            "uploaded_videos",
            "received_within_size",
            "received_bytes BETWEEN 0 AND size_bytes",
        ),
        _check(
            "uploaded_videos",
            "failure_explained",
            "status <> 'failed' OR error_message IS NOT NULL",
        ),
        _check(
            "uploaded_videos",
            "video_needs_product",
            "video_id IS NULL OR (video_id = id AND product_id IS NOT NULL AND status = 'ready')",
        ),
        _check("uploaded_videos", "ready_has_result", "status <> 'ready' OR result IS NOT NULL"),
        _reference("product_id", "products"),
        _reference("video_id", "videos"),
        _reference("actor_id", "admin_users", ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_uploaded_videos")),
    )
    op.create_index(op.f("ix_uploaded_videos_created_at"), "uploaded_videos", ["created_at"])
    op.create_table(
        "retention_settings",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False),
        _moment("enabled_at", nullable=True),
        _moment("updated_at", server_default=sa.func.now()),
        _check("retention_settings", "single_row", "id = 1"),
        _check("retention_settings", "enabled_has_date", "enabled = (enabled_at IS NOT NULL)"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_retention_settings")),
    )
    op.execute("REVOKE DELETE ON uploaded_videos, retention_settings FROM affiliate_app")


def downgrade() -> None:
    sent = op.get_bind().scalar(
        sa.text(
            "SELECT (SELECT count(*) FROM uploaded_videos WHERE deleted_at IS NULL)"
            " + (SELECT count(*) FROM videos WHERE origin = 'upload' AND deleted_at IS NOT NULL)"
        )
    )
    if sent:
        raise RuntimeError(
            f"{sent} vídeo(s) enviado(s) prontos ou ligados a rascunhos antigos. A versão anterior"
            " não sabe mostrá-los: restaure a cópia de segurança feita antes da atualização."
        )
    op.drop_table("retention_settings")
    op.drop_table("uploaded_videos")
    op.drop_constraint(op.f("ck_video_jobs_removal_reason_known"), "video_jobs")
    op.drop_column("video_jobs", "removal_reason")
    op.drop_column("video_jobs", "keep_file")
    op.drop_constraint(op.f("ck_videos_origin_known"), "videos")
    op.drop_column("videos", "origin")
