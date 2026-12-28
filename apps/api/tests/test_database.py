import uuid

import pytest
from sqlalchemy import inspect, text
from sqlalchemy.exc import IntegrityError

from app.modules.auth.models import AdminUser
from tests.conftest import run_alembic


def test_models_match_migrations():
    result = run_alembic("check")
    assert result.returncode == 0, result.stdout + result.stderr


def test_migrations_are_reversible(owner_engine):
    assert run_alembic("downgrade", "base").returncode == 0
    try:
        assert inspect(owner_engine).get_table_names() == ["alembic_version"]
    finally:
        assert run_alembic("upgrade", "head").returncode == 0
    assert set(inspect(owner_engine).get_table_names()) == {
        "admin_recovery_codes",
        "admin_sessions",
        "admin_users",
        "affiliate_links",
        "alembic_version",
        "categories",
        "change_events",
        "content_versions",
        "contents",
        "link_conversions",
        "retention_settings",
        "uploaded_videos",
        "oauth_attempts",
        "social_connections",
        "landing_items",
        "landing_pages",
        "media_assets",
        "media_license_proofs",
        "media_products",
        "metric_entries",
        "import_batches",
        "import_items",
        "metric_imports",
        "integration_settings",
        "publication_events",
        "publications",
        "post_drafts",
        "products",
        "video_jobs",
        "videos",
    }


@pytest.mark.parametrize("singleton", [True, False])
def test_database_itself_refuses_second_admin(db, admin, singleton):
    db.add(
        AdminUser(id=uuid.uuid4(), singleton=singleton, email="b@example.com", password_hash="x")
    )
    with pytest.raises(IntegrityError):
        db.commit()


def test_deleting_admin_removes_sessions(client, db, admin, login):
    login(client)
    db.execute(text("DELETE FROM admin_users"))
    db.commit()
    assert db.scalar(text("SELECT count(*) FROM admin_sessions")) == 0
