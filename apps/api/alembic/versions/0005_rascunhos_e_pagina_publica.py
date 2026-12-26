"""rascunhos para redes sociais e página pública

Revision ID: 0005
Revises: 0004
"""

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def _timestamp(name: str) -> sa.Column:
    return sa.Column(name, sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False)


def _reference(table: str, column: str, target: str) -> sa.ForeignKeyConstraint:
    return sa.ForeignKeyConstraint(
        [column], [f"{target}.id"], name=op.f(f"fk_{table}_{column}_{target}")
    )


def upgrade() -> None:
    op.create_table(
        "post_drafts",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("product_id", sa.Uuid(), nullable=False),
        sa.Column("network", sa.String(20), nullable=False),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("video_job_id", sa.Uuid()),
        sa.Column("link_id", sa.Uuid()),
        sa.Column("content_id", sa.Uuid()),
        sa.Column("caption", sa.Text(), nullable=False),
        sa.Column("hashtags", postgresql.JSONB(), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("review_note", sa.String(1000)),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("claims_confirmed_at", sa.DateTime(timezone=True)),
        sa.Column("approved_at", sa.DateTime(timezone=True)),
        sa.Column("approved_link_url", sa.String(2048)),
        sa.Column("search_text", sa.Text(), nullable=False),
        _timestamp("created_at"),
        _timestamp("updated_at"),
        sa.Column("deleted_at", sa.DateTime(timezone=True)),
        sa.CheckConstraint(
            "network IN ('tiktok', 'instagram')", name=op.f("ck_post_drafts_network_known")
        ),
        sa.CheckConstraint(
            "status IN ('draft', 'in_review', 'changes_requested', 'approved')",
            name=op.f("ck_post_drafts_status_known"),
        ),
        sa.CheckConstraint(
            "status <> 'approved' OR (approved_at IS NOT NULL AND approved_link_url IS NOT NULL)",
            name=op.f("ck_post_drafts_approval_recorded"),
        ),
        sa.CheckConstraint(
            "status <> 'changes_requested' OR review_note IS NOT NULL",
            name=op.f("ck_post_drafts_changes_explained"),
        ),
        _reference("post_drafts", "product_id", "products"),
        _reference("post_drafts", "video_job_id", "video_jobs"),
        _reference("post_drafts", "link_id", "affiliate_links"),
        _reference("post_drafts", "content_id", "contents"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_post_drafts")),
    )
    op.create_index(op.f("ix_post_drafts_product_id"), "post_drafts", ["product_id"])
    op.create_index(op.f("ix_post_drafts_video_job_id"), "post_drafts", ["video_job_id"])

    op.create_table(
        "landing_pages",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("title", sa.String(80), nullable=False),
        sa.Column("intro", sa.String(400), nullable=False),
        sa.Column("published", sa.Boolean(), nullable=False),
        sa.Column("claims_confirmed_at", sa.DateTime(timezone=True)),
        _timestamp("updated_at"),
        sa.CheckConstraint(
            "id = '00000000-0000-0000-0000-000000000001'", name=op.f("ck_landing_pages_single_page")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_landing_pages")),
    )
    op.create_table(
        "landing_items",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("product_id", sa.Uuid(), nullable=False),
        sa.Column("link_id", sa.Uuid()),
        sa.Column("media_id", sa.Uuid()),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("show_price", sa.Boolean(), nullable=False),
        sa.Column("visible", sa.Boolean(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("claims_confirmed_at", sa.DateTime(timezone=True)),
        _timestamp("created_at"),
        _reference("landing_items", "product_id", "products"),
        _reference("landing_items", "link_id", "affiliate_links"),
        _reference("landing_items", "media_id", "media_assets"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_landing_items")),
        sa.UniqueConstraint("product_id", name=op.f("uq_landing_items_product_id")),
    )

    # Itens da página podem ser removidos: são só uma vitrine, e o histórico registra.
    op.execute("REVOKE DELETE ON post_drafts, landing_pages FROM affiliate_app")


def downgrade() -> None:
    op.execute(
        "DELETE FROM change_events WHERE entity_type IN ('post_draft', 'landing', 'landing_item')"
    )
    op.drop_table("landing_items")
    op.drop_table("landing_pages")
    op.drop_table("post_drafts")
