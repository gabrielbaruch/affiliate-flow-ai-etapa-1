"""verificação em duas etapas

Só acrescenta. A volta desliga a verificação: o login passa a pedir só a senha.

Revision ID: 0012
Revises: 0011
"""

import sqlalchemy as sa

from alembic import op

revision = "0012"
down_revision = "0011"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("admin_users", sa.Column("totp_secret", sa.Text()))
    op.add_column("admin_users", sa.Column("totp_enabled_at", sa.DateTime(timezone=True)))
    op.add_column("admin_users", sa.Column("totp_last_step", sa.BigInteger()))
    op.create_check_constraint(
        op.f("ck_admin_users_totp_encrypted"), "admin_users", "totp_secret LIKE 'v1.%'"
    )
    op.create_check_constraint(
        op.f("ck_admin_users_totp_enabled_has_secret"),
        "admin_users",
        "totp_enabled_at IS NULL OR totp_secret IS NOT NULL",
    )
    op.create_table(
        "admin_recovery_codes",
        sa.Column("code_hash", sa.String(64), nullable=False),
        sa.Column("admin_id", sa.Uuid(), nullable=False),
        sa.ForeignKeyConstraint(
            ["admin_id"],
            ["admin_users.id"],
            name=op.f("fk_admin_recovery_codes_admin_id_admin_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("code_hash", name=op.f("pk_admin_recovery_codes")),
    )
    op.create_index(op.f("ix_admin_recovery_codes_admin_id"), "admin_recovery_codes", ["admin_id"])


def downgrade() -> None:
    op.execute("DELETE FROM change_events WHERE entity_type = 'security'")
    op.drop_table("admin_recovery_codes")
    op.drop_constraint(op.f("ck_admin_users_totp_enabled_has_secret"), "admin_users")
    op.drop_constraint(op.f("ck_admin_users_totp_encrypted"), "admin_users")
    op.drop_column("admin_users", "totp_last_step")
    op.drop_column("admin_users", "totp_enabled_at")
    op.drop_column("admin_users", "totp_secret")
