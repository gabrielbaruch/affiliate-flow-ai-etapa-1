"""A importação só acrescenta: ir e voltar não muda os produtos já cadastrados."""

import uuid

from sqlalchemy import text

from tests.conftest import run_alembic

INSERT = """
INSERT INTO products (id, name, platform, product_url, external_id, price, commission_percent,
    values_checked_at, features, notes, search_text)
VALUES (:id, 'Fone Áudio', 'shopee', 'https://x', '1.2', 10.5, 7, '2026-01-02T03:04:05Z',
    '["Preto"]', 'nota', 'fone audio')
"""
COLUMNS = (
    "id, name, platform, product_url, external_id, category_id, price, commission_percent,"
    " values_checked_at, features, notes, search_text, created_at, updated_at, deleted_at"
)


def test_products_survive_the_round_trip(owner_engine):
    product = uuid.uuid4()

    def read(columns=COLUMNS):
        with owner_engine.connect() as connection:
            return connection.execute(text(f"SELECT {columns} FROM products")).one()

    assert run_alembic("downgrade", "0006").returncode == 0
    try:
        with owner_engine.begin() as connection:
            connection.execute(text(INSERT), {"id": product})
        before = read()
        assert run_alembic("upgrade", "head").returncode == 0
        assert read() == before
        assert tuple(read("description, seller, rating, image_url, field_checks")) == (
            None,
            None,
            None,
            None,
            {},
        )
        with owner_engine.begin() as connection:
            connection.execute(text("UPDATE products SET seller = 'Loja', updated_at = updated_at"))
        result = run_alembic("downgrade", "0006")
        assert result.returncode == 0, result.stderr
        assert read() == before
    finally:
        result = run_alembic("upgrade", "head")
        assert result.returncode == 0, result.stderr
