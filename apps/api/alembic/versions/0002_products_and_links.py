"""produtos, links de afiliado, categorias, imagens e histórico

Revision ID: 0002
Revises: 0001
"""

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None

ACTIVE = sa.text("deleted_at IS NULL")


def _created_at(name: str = "created_at") -> sa.Column:
    return sa.Column(name, sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False)


def upgrade() -> None:
    op.create_table(
        "categories",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(80), nullable=False),
        sa.Column("name_key", sa.String(320), nullable=False),
        _created_at(),
        sa.Column("deleted_at", sa.DateTime(timezone=True)),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_categories")),
    )
    op.create_index(
        "uq_categories_name_key_active",
        "categories",
        ["name_key"],
        unique=True,
        postgresql_where=ACTIVE,
    )

    op.create_table(
        "products",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("platform", sa.String(20), nullable=False),
        sa.Column("product_url", sa.String(2048), nullable=False),
        sa.Column("external_id", sa.String(100), nullable=False),
        sa.Column("category_id", sa.Uuid()),
        sa.Column("price", sa.Numeric(12, 2), nullable=False),
        sa.Column("commission_percent", sa.Numeric(5, 2)),
        sa.Column("values_checked_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("notes", sa.Text()),
        sa.Column("search_text", sa.Text(), nullable=False),
        _created_at(),
        _created_at("updated_at"),
        sa.Column("deleted_at", sa.DateTime(timezone=True)),
        sa.CheckConstraint(
            "platform IN ('shopee', 'mercado_livre')", name=op.f("ck_products_platform_known")
        ),
        sa.CheckConstraint("price > 0", name=op.f("ck_products_price_positive")),
        sa.CheckConstraint(
            "commission_percent BETWEEN 0 AND 100", name=op.f("ck_products_commission_range")
        ),
        sa.ForeignKeyConstraint(
            ["category_id"], ["categories.id"], name=op.f("fk_products_category_id_categories")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_products")),
    )
    op.create_index(op.f("ix_products_category_id"), "products", ["category_id"])
    op.create_index(
        "uq_products_platform_external_id_active",
        "products",
        ["platform", "external_id"],
        unique=True,
        postgresql_where=ACTIVE,
    )

    op.create_table(
        "affiliate_links",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("product_id", sa.Uuid(), nullable=False),
        sa.Column("url", sa.String(2048), nullable=False),
        sa.Column("label", sa.String(80)),
        sa.Column("official_confirmed_at", sa.DateTime(timezone=True), nullable=False),
        _created_at(),
        sa.Column("deleted_at", sa.DateTime(timezone=True)),
        sa.ForeignKeyConstraint(
            ["product_id"], ["products.id"], name=op.f("fk_affiliate_links_product_id_products")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_affiliate_links")),
    )
    op.create_index(op.f("ix_affiliate_links_product_id"), "affiliate_links", ["product_id"])
    op.create_index(
        "uq_affiliate_links_url_active",
        "affiliate_links",
        ["url"],
        unique=True,
        postgresql_where=ACTIVE,
    )

    op.create_table(
        "product_images",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("product_id", sa.Uuid(), nullable=False),
        sa.Column("content_type", sa.String(20), nullable=False),
        sa.Column("width", sa.Integer(), nullable=False),
        sa.Column("height", sa.Integer(), nullable=False),
        sa.Column("authorization_source", sa.String(40), nullable=False),
        sa.Column("authorization_note", sa.String(300)),
        sa.Column("content", sa.LargeBinary(), nullable=False),
        sa.Column("thumbnail", sa.LargeBinary(), nullable=False),
        _created_at(),
        sa.Column("deleted_at", sa.DateTime(timezone=True)),
        sa.CheckConstraint(
            "authorization_source IN"
            " ('own', 'platform_affiliate_material', 'seller_permission', 'licensed')",
            name=op.f("ck_product_images_authorization_known"),
        ),
        sa.ForeignKeyConstraint(
            ["product_id"], ["products.id"], name=op.f("fk_product_images_product_id_products")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_product_images")),
    )
    op.create_index(op.f("ix_product_images_product_id"), "product_images", ["product_id"])

    op.create_table(
        "change_events",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=True), nullable=False),
        sa.Column("entity_type", sa.String(20), nullable=False),
        sa.Column("entity_id", sa.Uuid(), nullable=False),
        sa.Column("entity_label", sa.String(200), nullable=False),
        sa.Column("product_id", sa.Uuid()),
        sa.Column("action", sa.String(20), nullable=False),
        sa.Column("changes", postgresql.JSONB(), nullable=False),
        sa.Column("actor_id", sa.Uuid()),
        _created_at(),
        sa.ForeignKeyConstraint(
            ["product_id"], ["products.id"], name=op.f("fk_change_events_product_id_products")
        ),
        sa.ForeignKeyConstraint(
            ["actor_id"],
            ["admin_users.id"],
            name=op.f("fk_change_events_actor_id_admin_users"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_change_events")),
    )
    op.create_index("ix_change_events_product_id_id", "change_events", ["product_id", "id"])

    # A exclusão é sempre lógica e o histórico é imutável: o próprio banco garante os dois.
    op.execute(
        "REVOKE DELETE ON categories, products, affiliate_links, product_images FROM affiliate_app"
    )
    op.execute("REVOKE UPDATE, DELETE ON change_events FROM affiliate_app")


def downgrade() -> None:
    for table in ("change_events", "product_images", "affiliate_links", "products", "categories"):
        op.drop_table(table)
