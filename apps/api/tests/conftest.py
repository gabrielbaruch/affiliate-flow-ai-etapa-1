import os
import subprocess

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import URL, create_engine, text

from app.core.config import REDIS_DB_BROKER, REDIS_DB_RESULTS, get_settings
from app.core.database import get_sessionmaker
from app.core.redis import get_redis
from app.modules.auth import service
from app.modules.health.service import API_ROOT
from app.modules.voice import registry
from tests.fake_voice import FakeVoice

ADMIN_EMAIL = "admin@example.com"
ADMIN_PASSWORD = "frase-longa-de-teste-42"
ORIGIN = {"Origin": "http://testserver"}

# Os testes apagam dados. Esta trava impede que rodem em outro banco.
_settings = get_settings()
if _settings.app_env != "test" or not _settings.db_name.endswith("_test"):
    pytest.exit("Testes só rodam com APP_ENV=test e um banco terminado em _test.")


def run_alembic(*args: str) -> subprocess.CompletedProcess[str]:
    """Mesmo comando e mesmo papel (dono do schema) do serviço migrate."""
    env = os.environ | {
        "DB_USER": os.environ["TEST_DB_OWNER_USER"],
        "DB_PASSWORD": os.environ["TEST_DB_OWNER_PASSWORD"],
    }
    return subprocess.run(
        ["alembic", *args],
        cwd=API_ROOT,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )


@pytest.fixture(scope="session", autouse=True)
def migrated_database():
    result = run_alembic("upgrade", "head")
    assert result.returncode == 0, result.stderr


@pytest.fixture(scope="session")
def owner_engine():
    engine = create_engine(
        URL.create(
            "postgresql+psycopg",
            username=os.environ["TEST_DB_OWNER_USER"],
            password=os.environ["TEST_DB_OWNER_PASSWORD"],
            host=_settings.db_host,
            port=_settings.db_port,
            database=_settings.db_name,
        )
    )
    yield engine
    engine.dispose()


@pytest.fixture(autouse=True)
def clean_state(owner_engine):
    with owner_engine.begin() as connection:
        connection.execute(
            text(
                "TRUNCATE publication_events, publications, integration_settings,"
                " oauth_attempts, social_connections,"
                " change_events, link_conversions, import_items, import_batches,"
                " metric_entries, metric_imports,"
                " landing_items, landing_pages, post_drafts,"
                " uploaded_videos, retention_settings,"
                " video_jobs, videos, content_versions, contents,"
                " media_license_proofs, media_products, media_assets,"
                " affiliate_links, products, categories,"
                " admin_recovery_codes, admin_sessions, admin_users"
            )
        )
    redis = get_redis()
    redis.flushdb()
    for db in (REDIS_DB_BROKER, REDIS_DB_RESULTS):
        redis.__class__.from_url(_settings.redis_url(db)).flushdb()


@pytest.fixture(autouse=True)
def video_dir(tmp_path, monkeypatch):
    folder = tmp_path / "videos"
    folder.mkdir()
    monkeypatch.setattr(get_settings(), "video_dir", folder)
    return folder


@pytest.fixture
def voice(monkeypatch):
    """Voz de mentira, no lugar do serviço real, que tem os próprios testes em apps/voz."""
    fake = FakeVoice()
    monkeypatch.setattr(registry, "_providers", [fake])
    return fake


@pytest.fixture
def db():
    with get_sessionmaker()() as session:
        yield session


@pytest.fixture
def admin(db):
    return service.create_admin(db, ADMIN_EMAIL, ADMIN_PASSWORD)


@pytest.fixture
def new_client():
    from app.main import app

    return lambda: TestClient(app, headers=ORIGIN)


@pytest.fixture
def client(new_client):
    return new_client()


@pytest.fixture
def login():
    def _login(client, email=ADMIN_EMAIL, password=ADMIN_PASSWORD):
        return client.post("/api/v1/auth/login", json={"email": email, "password": password})

    return _login


@pytest.fixture
def api(client, admin, login):
    """Cliente já autenticado."""
    assert login(client).status_code == 200
    return client


@pytest.fixture
def make_product(api):
    counter = iter(range(1000, 9999))

    def _make(**overrides):
        payload = {
            "name": "Fone Bluetooth",
            "platform": "shopee",
            "product_url": f"https://shopee.com.br/Fone-i.123.{next(counter)}",
            "price": "100.00",
            "commission_percent": "10",
        } | overrides
        response = api.post("/api/v1/products", json=payload)
        assert response.status_code == 201, response.text
        return response.json()

    return _make
