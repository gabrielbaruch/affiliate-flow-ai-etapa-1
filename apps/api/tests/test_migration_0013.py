"""O preço opcional preserva os cadastros antigos e nunca inventa um valor na volta."""

import uuid

from sqlalchemy import text

from tests.conftest import run_alembic
from tests.test_migration_0007 import INSERT


def test_prices_survive_and_the_way_back_never_invents_one(owner_engine):
    product = uuid.uuid4()

    def run(sql, **values):
        with owner_engine.begin() as connection:
            return connection.execute(text(sql), values)

    def read():
        return run("SELECT * FROM products").one()

    assert run_alembic("downgrade", "0012").returncode == 0
    try:
        run(INSERT, id=product)
        before = read()
        assert run_alembic("upgrade", "head").returncode == 0
        assert read() == before
        run("UPDATE products SET price = NULL, updated_at = updated_at")
        refused = run_alembic("downgrade", "0012")
        assert refused.returncode != 0
        assert "1 produto(s) sem preço" in refused.stderr
        assert read().price is None
        run("UPDATE products SET price = 10.5, updated_at = updated_at")
        result = run_alembic("downgrade", "0012")
        assert result.returncode == 0, result.stderr
        assert read() == before
    finally:
        run("UPDATE products SET price = 10.5 WHERE price IS NULL")
        result = run_alembic("upgrade", "head")
        assert result.returncode == 0, result.stderr
