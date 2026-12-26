import pytest
from pydantic import ValidationError
from sqlalchemy import create_engine

from app.core.config import Settings
from app.core.redis import get_redis
from app.modules.health import service as health


def test_live(client):
    response = client.get("/api/v1/health/live")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_ready_with_all_dependencies(client):
    response = client.get("/api/v1/health/ready")
    assert response.status_code == 200
    assert response.json()["checks"] == {"database": "ok", "migrations": "ok", "redis": "ok"}


def test_ready_fails_without_database(client, monkeypatch):
    dead = create_engine("postgresql+psycopg://u:segredo@127.0.0.1:1/x")
    monkeypatch.setattr(health, "get_engine", lambda: dead)
    response = client.get("/api/v1/health/ready")
    assert response.status_code == 503
    assert response.json()["checks"] == {"database": "error", "migrations": "error", "redis": "ok"}
    assert "segredo" not in response.text


def test_ready_fails_with_outdated_migration(client, monkeypatch):
    monkeypatch.setattr(health, "expected_revision", lambda: "9999")
    response = client.get("/api/v1/health/ready")
    assert response.status_code == 503
    assert response.json()["checks"]["migrations"] == "error"


def test_ready_fails_without_redis(client, monkeypatch):
    dead = get_redis().__class__(host="127.0.0.1", port=1, socket_connect_timeout=1)
    monkeypatch.setattr(health, "get_redis", lambda: dead)
    response = client.get("/api/v1/health/ready")
    assert response.status_code == 503
    assert response.json()["checks"]["redis"] == "error"


def test_production_requires_secure_cookie():
    with pytest.raises(ValidationError, match="COOKIE_SECURE"):
        Settings(app_env="production", cookie_secure=False)
    assert Settings(app_env="production", cookie_secure=True).cookie_secure


def test_unknown_host_is_rejected(client):
    assert client.get("/api/v1/health/live", headers={"Host": "evil.example"}).status_code == 400


def test_security_headers(client):
    headers = client.get("/api/v1/health/live").headers
    assert headers["x-content-type-options"] == "nosniff"
    assert headers["x-frame-options"] == "DENY"
    assert headers["cache-control"] == "no-store"
