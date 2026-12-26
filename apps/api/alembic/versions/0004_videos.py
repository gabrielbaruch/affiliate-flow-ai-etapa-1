"""produção de vídeos e comprovantes de licença

Revision ID: 0004
Revises: 0003
"""

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def _timestamp(name: str) -> sa.Column:
    return sa.Column(name, sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False)


def upgrade() -> None:
    op.add_column("media_assets", sa.Column("duration_ms", sa.Integer()))

    op.create_table(
        "media_license_proofs",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("media_id", sa.Uuid(), nullable=False),
        sa.Column("content_type", sa.String(30), nullable=False),
        sa.Column("size_bytes", sa.Integer(), nullable=False),
        sa.Column("content", sa.LargeBinary(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["media_id"],
            ["media_assets.id"],
            name=op.f("fk_media_license_proofs_media_id_media_assets"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_media_license_proofs")),
    )
    op.create_index(op.f("ix_media_license_proofs_media_id"), "media_license_proofs", ["media_id"])

    op.create_table(
        "videos",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("product_id", sa.Uuid(), nullable=False),
        sa.Column("content_id", sa.Uuid()),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("spec", postgresql.JSONB(), nullable=False),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("claims_confirmed_at", sa.DateTime(timezone=True)),
        sa.Column("search_text", sa.Text(), nullable=False),
        _timestamp("created_at"),
        _timestamp("updated_at"),
        sa.Column("deleted_at", sa.DateTime(timezone=True)),
        sa.ForeignKeyConstraint(
            ["product_id"], ["products.id"], name=op.f("fk_videos_product_id_products")
        ),
        sa.ForeignKeyConstraint(
            ["content_id"], ["contents.id"], name=op.f("fk_videos_content_id_contents")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_videos")),
    )
    op.create_index(op.f("ix_videos_product_id"), "videos", ["product_id"])

    op.create_table(
        "video_jobs",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("video_id", sa.Uuid(), nullable=False),
        sa.Column("kind", sa.String(10), nullable=False),
        sa.Column("status", sa.String(10), nullable=False),
        sa.Column("progress", sa.Integer(), nullable=False),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("spec", postgresql.JSONB(), nullable=False),
        sa.Column("media", postgresql.JSONB(), nullable=False),
        sa.Column("error_message", sa.String(500)),
        sa.Column("error_detail", sa.Text()),
        _timestamp("created_at"),
        sa.Column("started_at", sa.DateTime(timezone=True)),
        _timestamp("heartbeat_at"),
        sa.Column("finished_at", sa.DateTime(timezone=True)),
        sa.Column("size_bytes", sa.Integer()),
        sa.Column("sha256", sa.String(64)),
        sa.Column("width", sa.Integer()),
        sa.Column("height", sa.Integer()),
        sa.Column("duration_ms", sa.Integer()),
        sa.Column("has_sound", sa.Boolean()),
        sa.Column("file_removed_at", sa.DateTime(timezone=True)),
        sa.CheckConstraint("kind IN ('preview', 'export')", name=op.f("ck_video_jobs_kind_known")),
        sa.CheckConstraint(
            "status IN ('queued', 'running', 'succeeded', 'failed', 'canceled')",
            name=op.f("ck_video_jobs_status_known"),
        ),
        sa.CheckConstraint(
            "status <> 'failed' OR error_message IS NOT NULL",
            name=op.f("ck_video_jobs_failure_explained"),
        ),
        sa.ForeignKeyConstraint(
            ["video_id"], ["videos.id"], name=op.f("fk_video_jobs_video_id_videos")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_video_jobs")),
    )
    op.create_index("ix_video_jobs_video_id_created_at", "video_jobs", ["video_id", "created_at"])
    op.create_index(
        "uq_video_jobs_active",
        "video_jobs",
        ["video_id", "kind"],
        unique=True,
        postgresql_where=sa.text("status IN ('queued', 'running')"),
    )

    op.execute("REVOKE UPDATE, DELETE ON media_license_proofs FROM affiliate_app")
    op.execute("REVOKE DELETE ON videos, video_jobs FROM affiliate_app")


def downgrade() -> None:
    op.execute("DELETE FROM change_events WHERE entity_type = 'video'")
    op.drop_table("video_jobs")
    op.drop_table("videos")
    op.drop_table("media_license_proofs")
    op.drop_column("media_assets", "duration_ms")
