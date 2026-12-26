"""importação de produtos: fila, dados do anúncio e origem de cada dado

Só acrescenta: nenhuma linha existente é alterada. A volta remove a fila e os campos novos,
então faça uma cópia de segurança antes.

Revision ID: 0007
Revises: 0006
"""

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

from alembic import op

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None

PRODUCT_COLUMNS = ("description", "seller", "rating", "image_url", "field_checks")


def _timestamp(name: str) -> sa.Column:
    return sa.Column(name, sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False)


def _checks() -> sa.Column:
    return sa.Column("field_checks", JSONB(), server_default="{}", nullable=False)


def _check(name: str, condition: str) -> sa.CheckConstraint:
    return sa.CheckConstraint(condition, name=op.f(f"ck_import_items_{name}"))


def _reference(column: str, target: str) -> sa.ForeignKeyConstraint:
    return sa.ForeignKeyConstraint(
        [column], [f"{target}.id"], name=op.f(f"fk_import_items_{column}_{target}")
    )


def upgrade() -> None:
    op.add_column("products", sa.Column("description", sa.Text()))
    op.add_column("products", sa.Column("seller", sa.String(200)))
    op.add_column("products", sa.Column("rating", sa.Numeric(3, 2)))
    op.add_column("products", sa.Column("image_url", sa.String(2048)))
    op.add_column("products", _checks())
    op.create_check_constraint(
        op.f("ck_products_rating_range"), "products", "rating BETWEEN 0 AND 5"
    )

    op.create_table(
        "import_batches",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("source", sa.String(10), nullable=False),
        sa.Column("label", sa.String(200), nullable=False),
        sa.Column("created_count", sa.Integer(), nullable=False),
        sa.Column("skipped_count", sa.Integer(), nullable=False),
        _timestamp("created_at"),
        sa.Column("undone_at", sa.DateTime(timezone=True)),
        sa.CheckConstraint(
            "source IN ('urls', 'csv')", name=op.f("ck_import_batches_source_known")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_import_batches")),
    )
    op.create_table(
        "import_items",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("batch_id", sa.Uuid(), nullable=False),
        sa.Column("line", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(10), nullable=False),
        sa.Column("platform", sa.String(20), nullable=False),
        sa.Column("product_url", sa.String(2048)),
        sa.Column("external_id", sa.String(100)),
        sa.Column("affiliate_url", sa.String(2048)),
        sa.Column("product_id", sa.Uuid()),
        sa.Column("name", sa.String(200)),
        sa.Column("description", sa.Text()),
        sa.Column("price", sa.Numeric(12, 2)),
        sa.Column("image_url", sa.String(2048)),
        sa.Column("category_id", sa.Uuid()),
        sa.Column("seller", sa.String(200)),
        sa.Column("rating", sa.Numeric(3, 2)),
        sa.Column("commission_percent", sa.Numeric(5, 2)),
        _checks(),
        _timestamp("created_at"),
        _timestamp("updated_at"),
        _check("status_known", "status IN ('pending', 'completed', 'discarded')"),
        _check("platform_known", "platform IN ('shopee', 'mercado_livre')"),
        _check("has_url", "num_nonnulls(product_url, affiliate_url) > 0"),
        _check("external_id_follows_url", "(product_url IS NULL) = (external_id IS NULL)"),
        _check("completed_linked", "status <> 'completed' OR product_id IS NOT NULL"),
        _check("price_positive", "price > 0"),
        _check("commission_range", "commission_percent BETWEEN 0 AND 100"),
        _check("rating_range", "rating BETWEEN 0 AND 5"),
        _reference("batch_id", "import_batches"),
        _reference("product_id", "products"),
        _reference("category_id", "categories"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_import_items")),
    )
    for column in ("batch_id", "status", "product_id"):
        op.create_index(op.f(f"ix_import_items_{column}"), "import_items", [column])
    op.create_index(
        "uq_import_items_external_id_pending",
        "import_items",
        ["platform", "external_id"],
        unique=True,
        postgresql_where=sa.text("status = 'pending' AND product_id IS NULL"),
    )
    op.create_index(
        "uq_import_items_affiliate_url_pending",
        "import_items",
        ["affiliate_url"],
        unique=True,
        postgresql_where=sa.text("status = 'pending'"),
    )
    op.execute("REVOKE DELETE ON import_batches, import_items FROM affiliate_app")


def downgrade() -> None:
    op.execute("DELETE FROM change_events WHERE entity_type = 'product_import'")
    op.drop_table("import_items")
    op.drop_table("import_batches")
    op.drop_constraint(op.f("ck_products_rating_range"), "products")
    for column in reversed(PRODUCT_COLUMNS):
        op.drop_column("products", column)
