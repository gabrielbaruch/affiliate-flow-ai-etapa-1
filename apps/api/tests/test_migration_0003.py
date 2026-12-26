"""As imagens cadastradas na Etapa 2 precisam sobreviver à mudança para a biblioteca."""

import uuid

from sqlalchemy import text

from tests.conftest import run_alembic

INSERT = """
INSERT INTO products (id, name, platform, product_url, external_id, price, values_checked_at,
    search_text) VALUES (:product, 'Fone Áudio', 'shopee', 'https://x', '1.2', 10, now(), '');
"""
IMAGE = """
INSERT INTO product_images (id, product_id, content_type, width, height, authorization_source,
    authorization_note, content, thumbnail, deleted_at)
VALUES (:id, :product, 'image/png', 3, 2, :source, 'nota', :content, 'mini', :deleted)
"""


def test_stage_two_images_are_kept(owner_engine):
    product = uuid.uuid4()
    images = {
        source: uuid.uuid4()
        for source in ("own", "platform_affiliate_material", "seller_permission", "licensed")
    }
    assert run_alembic("downgrade", "0002").returncode == 0
    try:
        with owner_engine.begin() as connection:
            connection.execute(text(INSERT), {"product": product})
            for source, image in images.items():
                deleted = "2026-01-01" if source == "own" else None
                values = {"id": image, "product": product, "source": source, "deleted": deleted}
                connection.execute(text(IMAGE), values | {"content": source.encode()})
    finally:
        result = run_alembic("upgrade", "head")
        assert result.returncode == 0, result.stderr

    query = text(
        "SELECT m.id, m.license, m.content, m.size_bytes, m.search_text, m.deleted_at IS NOT NULL,"
        " mp.product_id FROM media_assets m JOIN media_products mp ON mp.media_id = m.id"
    )
    with owner_engine.connect() as connection:
        rows = {row[0]: tuple(row[1:]) for row in connection.execute(query)}
    licenses = {
        "own": "own_rights",
        "platform_affiliate_material": "affiliate_program_terms",
        "seller_permission": "written_permission",
        "licensed": "commercial_license",
    }
    assert rows == {
        image: (
            licenses[source],
            source.encode(),
            len(source),
            "fone audio nota",
            source == "own",
            product,
        )
        for source, image in images.items()
    }

    # E a volta também preserva as imagens.
    assert run_alembic("downgrade", "0002").returncode == 0
    try:
        with owner_engine.connect() as connection:
            back = connection.execute(text("SELECT id, authorization_source FROM product_images"))
            assert {row[1]: row[0] for row in back} == images
    finally:
        assert run_alembic("upgrade", "head").returncode == 0
