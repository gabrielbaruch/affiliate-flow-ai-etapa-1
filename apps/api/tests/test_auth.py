import io
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta

import pytest
from redis import Redis
from sqlalchemy import func, select, update

from app import cli
from app.core.config import get_settings
from app.core.redis import get_redis
from app.main import app
from app.modules.auth import service
from app.modules.auth.dependencies import session_cookie
from app.modules.auth.models import AdminSession, AdminUser
from app.modules.auth.passwords import WeakPasswordError
from tests.conftest import ADMIN_EMAIL, ADMIN_PASSWORD

ME = "/api/v1/auth/me"
LOGOUT = "/api/v1/auth/logout"


def test_login_me_logout(client, admin, login):
    assert client.get(ME).status_code == 401

    response = login(client)
    assert response.status_code == 200
    assert response.json() == {"id": str(admin.id), "email": ADMIN_EMAIL}
    assert client.get(ME).json()["email"] == ADMIN_EMAIL

    token = client.cookies[session_cookie(get_settings())]
    assert client.post(LOGOUT).status_code == 204
    assert client.get(ME).status_code == 401
    # O token antigo não volta a valer mesmo se tiver sido copiado.
    assert (
        client.get(ME, headers={"Cookie": f"{session_cookie(get_settings())}={token}"}).status_code
        == 401
    )


def test_cookie_flags(client, admin, login, monkeypatch):
    cookie = login(client).headers["set-cookie"].lower()
    assert "httponly" in cookie
    assert "samesite=strict" in cookie
    assert "secure" not in cookie

    monkeypatch.setattr(get_settings(), "cookie_secure", True)
    secure = login(client).headers["set-cookie"]
    # O navegador só aceita __Host- com Secure, Path=/ e sem Domain.
    assert secure.startswith("__Host-affiliate_session=")
    assert "; Secure" in secure and "Path=/" in secure and "domain" not in secure.lower()


def test_email_is_case_insensitive(client, admin, login):
    assert login(client, email="ADMIN@Example.com").status_code == 200


def test_wrong_password_and_unknown_email_are_indistinguishable(client, admin, login):
    wrong = login(client, password="senha-errada-qualquer")
    unknown = login(client, email="outra@example.com")
    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json() == unknown.json()
    assert "set-cookie" not in wrong.headers


def test_secrets_are_not_stored_in_plain_text(client, admin, login, db):
    login(client)
    token = client.cookies[session_cookie(get_settings())]
    stored = db.scalar(select(AdminSession.token_hash))
    assert stored != token and len(stored) == 64
    assert admin.password_hash.startswith("$argon2id$")
    assert ADMIN_PASSWORD not in admin.password_hash


def test_validation_error_does_not_echo_password(client):
    response = client.post(
        "/api/v1/auth/login", json={"email": "invalido", "password": "minha-senha-secreta"}
    )
    assert response.status_code == 422
    assert "minha-senha-secreta" not in response.text


def test_rate_limit_blocks_even_correct_password(client, admin, login):
    limit = get_settings().login_max_attempts_per_email
    for _ in range(limit):
        assert login(client, password="senha-errada-qualquer").status_code == 401
    blocked = login(client)
    assert blocked.status_code == 429
    assert 0 < int(blocked.headers["retry-after"]) <= get_settings().login_window_seconds


def test_rate_limit_holds_under_parallel_attempts(new_client, admin, login):
    with ThreadPoolExecutor(10) as pool:
        codes = list(
            pool.map(lambda _: login(new_client(), password="senha-errada").status_code, range(10))
        )
    limit = get_settings().login_max_attempts_per_email
    assert codes.count(401) == limit
    assert codes.count(429) == 10 - limit


def test_rate_limit_per_ip_covers_many_emails(client, admin, login, monkeypatch):
    monkeypatch.setattr(get_settings(), "login_max_attempts_per_ip", 3)
    codes = [login(client, email=f"x{i}@example.com").status_code for i in range(4)]
    assert codes == [401, 401, 401, 429]


def test_successful_login_resets_attempts(client, admin, login):
    for _ in range(3):
        for _ in range(3):
            login(client, password="senha-errada-qualquer")
        assert login(client).status_code == 200


def test_login_fails_closed_without_redis(client, admin, login):
    dead = Redis(host="127.0.0.1", port=1, socket_connect_timeout=1)
    app.dependency_overrides[get_redis] = lambda: dead
    try:
        assert login(client).status_code == 503
    finally:
        app.dependency_overrides.clear()


@pytest.mark.parametrize("origin", ["http://evil.example", "null", None])
def test_csrf_origin_check(client, admin, login, origin):
    login(client)
    del client.headers["origin"]
    headers = {"Origin": origin} if origin else {}
    assert client.post(LOGOUT, headers=headers).status_code == 403
    assert client.get(ME).status_code == 200


@pytest.mark.parametrize(
    ("column", "age"),
    [
        ("last_seen_at", timedelta(minutes=get_settings().session_idle_minutes)),
        ("expires_at", timedelta(seconds=1)),
    ],
)
def test_expired_sessions_are_rejected_and_purged(client, admin, login, db, column, age):
    login(client)
    db.execute(update(AdminSession).values({column: datetime.now(UTC) - age}))
    db.commit()
    assert client.get(ME).status_code == 401
    assert service.purge_expired_sessions(db, get_settings()) == 1


def test_activity_extends_idle_but_not_absolute_expiry(client, admin, login, db):
    login(client)
    expires_at = db.scalar(select(AdminSession.expires_at))
    old = datetime.now(UTC) - timedelta(minutes=5)
    db.execute(update(AdminSession).values(last_seen_at=old))
    db.commit()
    assert client.get(ME).status_code == 200
    row = db.execute(select(AdminSession.last_seen_at, AdminSession.expires_at)).one()
    assert row.last_seen_at > old
    assert row.expires_at == expires_at


def test_every_route_except_public_ones_requires_login(client):
    public = {
        "/api/v1/health/live",
        "/api/v1/health/ready",
        "/api/v1/auth/login",
        "/api/v1/auth/login/code",
        "/api/v1/auth/logout",
        # A volta do login da rede chega sem sessão; test_connections.py confere a proteção.
        "/api/v1/connections/{network}/callback",
        "/api/v1/public/landing",
        "/api/v1/public/landing/items/{item_id}/image",
    }
    paths = {
        (method.upper(), path)
        for path, methods in app.openapi()["paths"].items()
        for method in methods
    }
    protected = {(m, p) for m, p in paths if p not in public}
    assert ("GET", "/api/v1/system/status") in protected
    for method, path in protected:
        assert client.request(method, path).status_code == 401, path


def test_second_admin_is_refused(db, admin):
    with pytest.raises(service.AdminAlreadyExistsError):
        service.create_admin(db, "segundo@example.com", ADMIN_PASSWORD)
    assert db.scalar(select(func.count()).select_from(AdminUser)) == 1


@pytest.mark.parametrize("password", ["curta", "a" * 20, "x" * 129])
def test_weak_passwords_are_refused(db, password):
    with pytest.raises(WeakPasswordError):
        service.create_admin(db, ADMIN_EMAIL, password)


def test_cli_create_and_reset(client, db, login, monkeypatch, capsys):
    def run(*args, password):
        monkeypatch.setattr("sys.stdin", io.StringIO(password + "\n"))
        cli.main([*args, "--password-stdin"])

    run("create-admin", "--email", ADMIN_EMAIL, password=ADMIN_PASSWORD)
    assert login(client).status_code == 200
    with pytest.raises(SystemExit, match="Já existe"):
        run("create-admin", "--email", "b@example.com", password=ADMIN_PASSWORD)

    run("reset-password", password="outra-frase-bem-longa-77")
    assert client.get(ME).status_code == 401
    assert login(client).status_code == 401
    assert login(client, password="outra-frase-bem-longa-77").status_code == 200
    assert ADMIN_PASSWORD not in capsys.readouterr().out
