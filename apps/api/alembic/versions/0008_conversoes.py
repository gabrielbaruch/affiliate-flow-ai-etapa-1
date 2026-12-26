"""conversão assistida de links de afiliado

Só acrescenta uma tabela. A volta remove os pedidos e o histórico de conversão;
os links já cadastrados nos produtos continuam.

Revision ID: 0008
Revises: 0007
"""

import sqlalchemy as sa

from alembic import op

revision = "0008"
down_revision = "0007"
branch_labels = None
depends_on = None


def _check(name: str, condition: str) -> sa.CheckConstraint:
    return sa.CheckConstraint(condition, name=op.f(f"ck_link_conversions_{name}"))


def _reference(column: str, target: str) -> sa.ForeignKeyConstraint:
    return sa.ForeignKeyConstraint(
        [column], [f"{target}.id"], name=op.f(f"fk_link_conversions_{column}_{target}")
    )


def upgrade() -> None:
    op.create_table(
        "link_conversions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("product_id", sa.Uuid(), nullable=False),
        sa.Column("platform", sa.String(20), nullable=False),
        sa.Column("status", sa.String(10), nullable=False),
        sa.Column("original_url", sa.String(2048), nullable=False),
        sa.Column("external_id", sa.String(100), nullable=False),
        sa.Column("converted_url", sa.String(2048)),
        sa.Column("link_id", sa.Uuid()),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column("closed_at", sa.DateTime(timezone=True)),
        _check("status_known", "status IN ('open', 'completed', 'cancelled')"),
        _check("platform_known", "platform IN ('shopee', 'mercado_livre')"),
        _check("completed_has_url", "(status = 'completed') = (converted_url IS NOT NULL)"),
        _check("link_follows_converted_url", "(converted_url IS NULL) = (link_id IS NULL)"),
        _check("closed_has_date", "(status = 'open') = (closed_at IS NULL)"),
        _reference("product_id", "products"),
        _reference("link_id", "affiliate_links"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_link_conversions")),
    )
    for column in ("product_id", "status", "link_id"):
        op.create_index(op.f(f"ix_link_conversions_{column}"), "link_conversions", [column])
    op.create_index(
        "uq_link_conversions_product_open",
        "link_conversions",
        ["product_id"],
        unique=True,
        postgresql_where=sa.text("status = 'open'"),
    )
    op.execute("REVOKE DELETE ON link_conversions FROM affiliate_app")


def downgrade() -> None:
    op.drop_table("link_conversions")
