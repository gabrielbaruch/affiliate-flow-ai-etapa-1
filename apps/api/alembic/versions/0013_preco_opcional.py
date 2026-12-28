"""preço opcional no cadastro

O cadastro passa a começar só com o link. Preço não informado fica vazio, nunca estimado.

A volta só é possível quando todos os produtos têm preço: preencher um valor aqui seria
inventar. Com produtos sem preço, ela para antes de mudar qualquer coisa e diz quantos são.

Revision ID: 0013
Revises: 0012
"""

import sqlalchemy as sa

from alembic import op

revision = "0013"
down_revision = "0012"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.alter_column("products", "price", existing_type=sa.Numeric(12, 2), nullable=True)


def downgrade() -> None:
    missing = op.get_bind().scalar(sa.text("SELECT count(*) FROM products WHERE price IS NULL"))
    if missing:
        raise RuntimeError(
            f"{missing} produto(s) sem preço. Informe o preço deles, inclusive dos excluídos,"
            " ou restaure a cópia de segurança feita antes da atualização."
        )
    op.alter_column("products", "price", existing_type=sa.Numeric(12, 2), nullable=False)
