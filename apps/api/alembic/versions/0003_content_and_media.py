"""fábrica de conteúdo e biblioteca de mídia

As imagens de produto da Etapa 2 passam para a biblioteca, com o mesmo identificador.

Revision ID: 0003
Revises: 0002
"""

import unicodedata

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def _timestamp(name: str) -> sa.Column:
    return sa.Column(name, sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False)


def _fold(value: str) -> str:
    decomposed = unicodedata.normalize("NFKD", value.casefold())
    return "".join(char for char in decomposed if not unicodedata.combining(char))


def upgrade() -> None:
    op.add_column(
        "products",
        sa.Column("features", postgresql.JSONB(), server_default="[]", nullable=False),
    )

    op.create_table(
        "media_assets",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("kind", sa.String(10), nullable=False),
        sa.Column("content_type", sa.String(30), nullable=False),
        sa.Column("size_bytes", sa.Integer(), nullable=False),
        sa.Column("width", sa.Integer()),
        sa.Column("height", sa.Integer()),
        sa.Column("origin", sa.String(40), nullable=False),
        sa.Column("source_url", sa.String(2048)),
        sa.Column("license", sa.String(40), nullable=False),
        sa.Column("license_note", sa.String(300)),
        sa.Column("attribution", sa.String(300)),
        sa.Column("license_expires_on", sa.Date()),
        sa.Column("rights_confirmed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("search_text", sa.Text(), nullable=False),
        sa.Column("content", sa.LargeBinary(), nullable=False),
        sa.Column("thumbnail", sa.LargeBinary()),
        _timestamp("created_at"),
        sa.Column("deleted_at", sa.DateTime(timezone=True)),
        sa.CheckConstraint(
            "kind IN ('image', 'video', 'audio')", name=op.f("ck_media_assets_kind_known")
        ),
        sa.CheckConstraint(
            "license <> 'cc_by' OR attribution IS NOT NULL",
            name=op.f("ck_media_assets_cc_by_needs_attribution"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_media_assets")),
    )
    # Sem compressão, o banco lê só o trecho pedido de um vídeo. Os formatos já são comprimidos.
    op.execute("ALTER TABLE media_assets ALTER COLUMN content SET STORAGE EXTERNAL")

    op.create_table(
        "media_products",
        sa.Column("media_id", sa.Uuid(), nullable=False),
        sa.Column("product_id", sa.Uuid(), nullable=False),
        sa.ForeignKeyConstraint(
            ["media_id"], ["media_assets.id"], name=op.f("fk_media_products_media_id_media_assets")
        ),
        sa.ForeignKeyConstraint(
            ["product_id"], ["products.id"], name=op.f("fk_media_products_product_id_products")
        ),
        sa.PrimaryKeyConstraint("media_id", "product_id", name=op.f("pk_media_products")),
    )
    op.create_index(op.f("ix_media_products_product_id"), "media_products", ["product_id"])

    op.execute(
        """
        INSERT INTO media_assets (
            id, title, kind, content_type, size_bytes, width, height, origin, license,
            license_note, rights_confirmed_at, search_text, content, thumbnail,
            created_at, deleted_at
        )
        SELECT i.id, p.name, 'image', i.content_type, octet_length(i.content), i.width, i.height,
            CASE i.authorization_source
                WHEN 'own' THEN 'own'
                WHEN 'platform_affiliate_material' THEN 'platform_affiliate_material'
                WHEN 'seller_permission' THEN 'seller'
                ELSE 'other'
            END,
            CASE i.authorization_source
                WHEN 'own' THEN 'own_rights'
                WHEN 'platform_affiliate_material' THEN 'affiliate_program_terms'
                WHEN 'seller_permission' THEN 'written_permission'
                ELSE 'commercial_license'
            END,
            i.authorization_note, i.created_at, '', i.content, i.thumbnail,
            i.created_at, i.deleted_at
        FROM product_images i JOIN products p ON p.id = i.product_id
        """
    )
    op.execute(
        "INSERT INTO media_products (media_id, product_id)"
        " SELECT id, product_id FROM product_images"
    )
    connection = op.get_bind()
    rows = connection.execute(sa.text("SELECT id, title, license_note FROM media_assets")).all()
    for row in rows:
        connection.execute(
            sa.text("UPDATE media_assets SET search_text = :text WHERE id = :id"),
            {"id": row.id, "text": _fold(" ".join(filter(None, (row.title, row.license_note))))},
        )
    op.drop_table("product_images")

    op.create_table(
        "contents",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("product_id", sa.Uuid(), nullable=False),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("current_version", sa.Integer(), nullable=False),
        sa.Column("search_text", sa.Text(), nullable=False),
        _timestamp("created_at"),
        _timestamp("updated_at"),
        sa.Column("deleted_at", sa.DateTime(timezone=True)),
        sa.ForeignKeyConstraint(
            ["product_id"], ["products.id"], name=op.f("fk_contents_product_id_products")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_contents")),
    )
    op.create_index(op.f("ix_contents_product_id"), "contents", ["product_id"])

    op.create_table(
        "content_versions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("content_id", sa.Uuid(), nullable=False),
        sa.Column("number", sa.Integer(), nullable=False),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("hook", sa.Text(), nullable=False),
        sa.Column("script", sa.Text(), nullable=False),
        sa.Column("cta", sa.Text(), nullable=False),
        sa.Column("caption", sa.Text(), nullable=False),
        sa.Column("hashtags", postgresql.JSONB(), nullable=False),
        sa.Column("origin", sa.String(20), nullable=False),
        sa.Column("provider", sa.String(40)),
        sa.Column("model", sa.String(80)),
        sa.Column("restored_from", sa.Integer()),
        sa.Column("claims_confirmed_at", sa.DateTime(timezone=True)),
        _timestamp("created_at"),
        sa.CheckConstraint(
            "origin IN ('manual', 'generated', 'restored')",
            name=op.f("ck_content_versions_origin_known"),
        ),
        sa.ForeignKeyConstraint(
            ["content_id"], ["contents.id"], name=op.f("fk_content_versions_content_id_contents")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_content_versions")),
    )
    op.create_index(
        "uq_content_versions_content_id_number",
        "content_versions",
        ["content_id", "number"],
        unique=True,
    )

    # Exclusão lógica e versões imutáveis, garantidas pelo banco.
    op.execute("REVOKE DELETE ON media_assets, contents FROM affiliate_app")
    op.execute("REVOKE UPDATE, DELETE ON content_versions FROM affiliate_app")


def downgrade() -> None:
    """Conteúdos, vídeos, áudios e imagens sem produto não existem na Etapa 2 e são perdidos."""
    op.drop_table("content_versions")
    op.drop_table("contents")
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
        _timestamp("created_at"),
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
    op.execute(
        """
        INSERT INTO product_images
        SELECT DISTINCT ON (m.id) m.id, mp.product_id, m.content_type, m.width, m.height,
            CASE m.license
                WHEN 'own_rights' THEN 'own'
                WHEN 'affiliate_program_terms' THEN 'platform_affiliate_material'
                WHEN 'written_permission' THEN 'seller_permission'
                ELSE 'licensed'
            END,
            m.license_note, m.content, m.thumbnail, m.created_at, m.deleted_at
        FROM media_assets m JOIN media_products mp ON mp.media_id = m.id
        WHERE m.kind = 'image'
        ORDER BY m.id, mp.product_id
        """
    )
    op.execute("REVOKE DELETE ON product_images FROM affiliate_app")
    op.drop_table("media_products")
    op.drop_table("media_assets")
    op.drop_column("products", "features")
