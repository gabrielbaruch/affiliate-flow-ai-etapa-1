"""resultados: registros e importações

Revision ID: 0006
Revises: 0005
"""

import sqlalchemy as sa

from alembic import op

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None


def _timestamp(name: str) -> sa.Column:
    return sa.Column(name, sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False)


def _reference(column: str, target: str) -> sa.ForeignKeyConstraint:
    return sa.ForeignKeyConstraint(
        [column], [f"{target}.id"], name=op.f(f"fk_metric_entries_{column}_{target}")
    )


def _check(name: str, condition: str) -> sa.CheckConstraint:
    return sa.CheckConstraint(condition, name=op.f(f"ck_metric_entries_{name}"))


def upgrade() -> None:
    op.create_table(
        "metric_imports",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("filename", sa.String(200), nullable=False),
        sa.Column("sha256", sa.String(64), nullable=False),
        sa.Column("created_count", sa.Integer(), nullable=False),
        sa.Column("skipped_count", sa.Integer(), nullable=False),
        _timestamp("created_at"),
        sa.Column("undone_at", sa.DateTime(timezone=True)),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_metric_imports")),
    )
    op.create_index(op.f("ix_metric_imports_sha256"), "metric_imports", ["sha256"])
    op.create_table(
        "metric_entries",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("occurred_on", sa.Date(), nullable=False),
        sa.Column("source", sa.String(20), nullable=False),
        sa.Column("product_id", sa.Uuid()),
        sa.Column("video_id", sa.Uuid()),
        sa.Column("views", sa.BigInteger()),
        sa.Column("clicks", sa.BigInteger()),
        sa.Column("sales", sa.BigInteger()),
        sa.Column("commission", sa.Numeric(12, 2)),
        sa.Column("evidence", sa.String(300)),
        sa.Column("evidence_key", sa.String(600), nullable=False),
        sa.Column("import_id", sa.Uuid()),
        _timestamp("created_at"),
        _timestamp("updated_at"),
        sa.Column("deleted_at", sa.DateTime(timezone=True)),
        _check(
            "source_known",
            "source IN ('tiktok', 'instagram', 'shopee', 'mercado_livre', 'other')",
        ),
        _check("some_metric_informed", "num_nonnulls(views, clicks, sales, commission) > 0"),
        _check("not_negative", "views >= 0 AND clicks >= 0 AND sales >= 0 AND commission >= 0"),
        _check("video_has_product", "video_id IS NULL OR product_id IS NOT NULL"),
        _check(
            "attribution_has_evidence",
            "(coalesce(sales, 0) = 0 AND coalesce(commission, 0) = 0)"
            " OR product_id IS NULL OR evidence IS NOT NULL",
        ),
        _reference("product_id", "products"),
        _reference("video_id", "videos"),
        _reference("import_id", "metric_imports"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_metric_entries")),
    )
    for column in ("occurred_on", "product_id", "video_id", "import_id"):
        op.create_index(op.f(f"ix_metric_entries_{column}"), "metric_entries", [column])
    op.create_index(
        "uq_metric_entries_active",
        "metric_entries",
        ["occurred_on", "source", "product_id", "video_id", "evidence_key"],
        unique=True,
        postgresql_nulls_not_distinct=True,
        postgresql_where=sa.text("deleted_at IS NULL"),
    )
    op.execute("REVOKE DELETE ON metric_entries, metric_imports FROM affiliate_app")


def downgrade() -> None:
    op.execute("DELETE FROM change_events WHERE entity_type IN ('metric', 'metric_import')")
    op.drop_table("metric_entries")
    op.drop_table("metric_imports")
