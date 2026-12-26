"""Permissões e garantias do banco para produtos, links, categorias e histórico."""

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError, ProgrammingError

from app.core.database import get_engine


def test_writes_require_known_origin(api, make_product):
    product = make_product()
    path = f"/api/v1/products/{product['id']}"
    evil = {"Origin": "http://evil.example"}
    assert api.delete(path, headers=evil).status_code == 403
    assert api.patch(path, json={"name": "Invadido"}, headers=evil).status_code == 403
    assert api.get(path).json()["name"] == product["name"]


def test_logged_out_visitor_sees_and_changes_nothing(new_client, make_product):
    product = make_product()
    stranger = new_client()
    path = f"/api/v1/products/{product['id']}"
    for response in (
        stranger.get("/api/v1/products"),
        stranger.get(path),
        stranger.patch(path, json={"name": "Invadido"}),
        stranger.delete(path),
        stranger.get("/api/v1/history"),
    ):
        assert response.status_code == 401
        assert product["name"] not in response.text


@pytest.mark.parametrize(
    "statement",
    [
        "DELETE FROM products",
        "DELETE FROM affiliate_links",
        "DELETE FROM media_assets",
        "DELETE FROM contents",
        "DELETE FROM content_versions",
        "UPDATE content_versions SET hook = 'x'",
        "DELETE FROM media_license_proofs",
        "UPDATE media_license_proofs SET content = 'x'",
        "DELETE FROM videos",
        "DELETE FROM video_jobs",
        "DELETE FROM post_drafts",
        "DELETE FROM publications",
        "DELETE FROM publication_events",
        "UPDATE publication_events SET message = 'x'",
        "DELETE FROM integration_settings",
        "DELETE FROM landing_pages",
        "DELETE FROM metric_entries",
        "DELETE FROM metric_imports",
        "DELETE FROM import_items",
        "DELETE FROM link_conversions",
        "DELETE FROM import_batches",
        "DELETE FROM categories",
        "DELETE FROM change_events",
        "UPDATE change_events SET action = 'x'",
    ],
)
def test_database_blocks_physical_delete_and_history_edits(statement):
    with get_engine().connect() as connection, pytest.raises(ProgrammingError) as error:
        connection.execute(text(statement))
    assert error.value.orig.sqlstate == "42501"


@pytest.mark.parametrize(
    "assignment", ["price = 0", "commission_percent = 101", "platform = 'amazon'"]
)
def test_database_constraints(make_product, db, assignment):
    make_product()
    with pytest.raises(IntegrityError):
        db.execute(text(f"UPDATE products SET {assignment}"))


def test_history_survives_admin_removal(api, make_product, db):
    make_product()
    db.execute(text("DELETE FROM admin_users"))
    db.commit()
    assert db.execute(text("SELECT count(*), count(actor_id) FROM change_events")).one() == (1, 0)


def test_failed_change_leaves_no_history(api, make_product, db):
    make_product(product_url="https://shopee.com.br/Fone-i.1.2")
    other = make_product()
    api.patch(
        f"/api/v1/products/{other['id']}", json={"product_url": "https://shopee.com.br/a-i.1.2"}
    )
    assert db.scalar(text("SELECT count(*) FROM change_events WHERE action = 'updated'")) == 0
