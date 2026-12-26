"""Conexões: login oficial, guarda dos acessos, validade, renovação e desconexão."""

import logging
import threading
import time
from datetime import UTC, datetime, timedelta
from urllib.parse import parse_qs, urlsplit

import pytest
from pydantic import SecretStr
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError, ProgrammingError

from app.core.config import get_settings
from app.core.database import get_engine
from app.core.http import _HideLoginCodes
from app.modules.connections import client, meta, tiktok, vault
from tests.conftest import run_alembic
from tests.fake_networks import META_SECRET, TIKTOK_SECRET, FakeNetworks

URL = "/api/v1/connections"
KEY = "ab" * 32


@pytest.fixture
def networks(monkeypatch):
    fake = FakeNetworks()
    monkeypatch.setattr(meta, "GRAPH", f"{fake.url}/graph")
    monkeypatch.setattr(tiktok, "API", fake.url)
    for name, value in {
        "connections_key": SecretStr(KEY),
        "meta_app_id": "1234",
        "meta_app_secret": SecretStr(META_SECRET),
        "tiktok_client_key": "chave-tiktok",
        "tiktok_client_secret": SecretStr(TIKTOK_SECRET),
    }.items():
        monkeypatch.setattr(get_settings(), name, value)
    yield fake
    fake.close()


def network(api, key):
    return next(item for item in api.get(URL).json() if item["key"] == key)


def start(api, fake, key, **options):
    response = api.post(f"{URL}/{key}/start", json=options)
    assert response.status_code == 200, response.text
    query = {k: v[0] for k, v in parse_qs(urlsplit(response.json()["url"]).query).items()}
    fake.redirect_uri = query["redirect_uri"]
    fake.challenge = query.get("code_challenge", "")
    return query


def come_back(browser, key, **query):
    response = browser.get(f"{URL}/{key}/callback", params=query)
    assert response.status_code == 200
    assert "url=/conexoes" in response.text
    return response


def connect(api, fake, key):
    query = start(api, fake, key)
    come_back(api, key, state=query["state"], code="codigo-bom")
    return network(api, key)


def rows(sql):
    with get_engine().connect() as connection:
        return connection.execute(text(sql)).mappings().all()


def change(sql, **values):
    with get_engine().begin() as connection:
        connection.execute(text(sql), values)


# --- desligado por padrão ---


def test_everything_is_off_without_the_app_credentials(api, monkeypatch):
    for item in api.get(URL).json():
        assert "Falta cadastrar" in item["unavailable_reason"]
        assert item["validated"] is False
        assert api.post(f"{URL}/{item['key']}/start", json={}).status_code == 409


@pytest.mark.parametrize("key", ["", "curta", "zz" * 32, "ab" * 31 + " a"])
def test_a_bad_key_blocks_the_connection(api, networks, monkeypatch, key):
    monkeypatch.setattr(get_settings(), "connections_key", SecretStr(key))
    assert "CONNECTIONS_KEY" in network(api, "tiktok")["unavailable_reason"]
    assert api.post(f"{URL}/tiktok/start", json={}).status_code == 409


def test_routes_require_login_and_origin(client, api, new_client):
    stranger = new_client()
    some = "00000000-0000-0000-0000-000000000000"
    assert stranger.get(URL).status_code == 401
    assert stranger.post(f"{URL}/tiktok/start", json={}).status_code == 401
    assert stranger.post(f"{URL}/{some}/check").status_code == 401
    assert stranger.delete(f"{URL}/{some}").status_code == 401
    evil = {"Origin": "http://evil.example"}
    assert api.post(f"{URL}/tiktok/start", json={}, headers=evil).status_code == 403
    assert api.post(f"{URL}/orkut/start", json={}).status_code == 404
    assert api.post(f"{URL}/{some}/check").status_code == 404


# --- login ---


def test_login_addresses_follow_the_official_rules(api, networks):
    query = start(api, networks, "tiktok")
    assert query["redirect_uri"] == "http://testserver/api/v1/connections/tiktok/callback"
    assert query["scope"] == "user.info.basic,video.upload"
    assert query["code_challenge_method"] == "S256"
    assert len(query["code_challenge"]) == 64
    assert TIKTOK_SECRET not in str(query)

    query = start(api, networks, "instagram")
    assert "business_management" not in query["scope"]
    assert query["response_type"] == "code"
    assert META_SECRET not in str(query)
    assert "business_management" in start(api, networks, "instagram", portfolio=True)["scope"]


def test_meta_configuration_replaces_the_scopes(api, networks, monkeypatch):
    monkeypatch.setattr(get_settings(), "meta_login_config_id", "555")
    query = start(api, networks, "instagram")
    assert query["config_id"] == "555" and "scope" not in query


@pytest.mark.parametrize(("key", "name"), [("instagram", "@loja_teste"), ("tiktok", "Loja Teste")])
def test_connects_and_never_shows_the_access(api, networks, key, name):
    result = connect(api, networks, key)
    [connection] = result["connections"]
    assert (connection["name"], connection["state"]) == (name, "connected")
    assert connection["missing_permissions"] == []
    assert result["last_attempt"]["status"] == "succeeded"
    [event] = api.get("/api/v1/history?entity_type=connection").json()["items"]
    assert event["action"] == "created" and name in event["entity_label"]

    # Nem a tela nem o banco mostram o acesso.
    [row] = rows("SELECT * FROM social_connections")
    exposed = api.get(URL).text + str(dict(row)) + str(rows("SELECT * FROM oauth_attempts"))
    for secret in ("pagina-", "pessoa-", "acesso-", "renova-", META_SECRET, TIKTOK_SECRET):
        assert secret not in exposed
    opened = vault.decrypt(row["access_token"], f"{row['id']}:access")
    assert opened == {"instagram": "pagina-loja_teste", "tiktok": "acesso-1"}[key]


def test_all_authorized_accounts_are_connected(api, networks):
    networks.pages.append(("17842", "outra_loja"))
    names = [c["name"] for c in connect(api, networks, "instagram")["connections"]]
    assert names == ["@loja_teste", "@outra_loja"]


def test_connecting_again_updates_the_same_account(api, networks):
    first = connect(api, networks, "tiktok")["connections"]
    second = connect(api, networks, "tiktok")["connections"]
    assert [c["id"] for c in first] == [c["id"] for c in second]


def test_page_without_instagram_is_explained(api, networks):
    networks.pages = []
    result = connect(api, networks, "instagram")
    assert result["connections"] == []
    assert "portfólio empresarial" in result["last_attempt"]["message"]


@pytest.mark.parametrize(
    ("query", "status", "message"),
    [
        ({"error": "access_denied"}, "cancelled", "Você cancelou"),
        ({"error": "<script>alert(1)</script>"}, "failed", "desconhecido"),
        ({}, "failed", "devolveu um erro"),
        ({"code": "codigo-ruim"}, "failed", "recusou o pedido"),
    ],
)
@pytest.mark.parametrize("key", ["instagram", "tiktok"])
def test_refused_logins(api, networks, key, query, status, message):
    state = start(api, networks, key)["state"]
    response = come_back(api, key, state=state, **query)
    assert "script" not in response.text
    attempt = network(api, key)["last_attempt"]
    assert attempt["status"] == status and message in attempt["message"]
    assert "<" not in attempt["message"] and "texto da plataforma" not in attempt["message"]
    assert rows("SELECT * FROM social_connections") == []


def test_return_needs_the_same_browser_and_works_once(api, networks, new_client):
    state = start(api, networks, "tiktok")["state"]
    calls = len(networks.requests)
    come_back(new_client(), "tiktok", state=state, code="codigo-bom")
    come_back(api, "tiktok", state="inventado", code="codigo-bom")
    come_back(api, "tiktok", code="codigo-bom")
    come_back(api, "instagram", state=state, code="codigo-bom")
    assert len(networks.requests) == calls

    cookie = api.cookies.get("affiliate_oauth_tiktok")
    come_back(api, "tiktok", state=state, code="codigo-bom")
    assert len(network(api, "tiktok")["connections"]) == 1
    calls = len(networks.requests)
    api.cookies.set("affiliate_oauth_tiktok", cookie)
    come_back(api, "tiktok", state=state, code="codigo-bom")
    assert len(networks.requests) == calls


def test_return_does_not_need_the_session_cookie(api, networks, new_client):
    state = start(api, networks, "tiktok")["state"]
    outside = new_client()
    outside.cookies.set("affiliate_oauth_tiktok", api.cookies.get("affiliate_oauth_tiktok"))
    come_back(outside, "tiktok", state=state, code="codigo-bom")
    assert outside.get(URL).status_code == 401
    assert len(network(api, "tiktok")["connections"]) == 1


def test_browser_mark_is_protected(api, networks):
    header = api.post(f"{URL}/tiktok/start", json={}).headers["set-cookie"].lower()
    for part in ("httponly", "samesite=lax", "path=/api/v1/connections/tiktok/callback"):
        assert part in header


def test_late_and_replaced_attempts_do_not_connect(api, networks):
    old = start(api, networks, "tiktok")["state"]
    new = start(api, networks, "tiktok")["state"]
    come_back(api, "tiktok", state=old, code="codigo-bom")
    assert networks.requests == []
    change("UPDATE oauth_attempts SET expires_at = now() WHERE status = 'pending'")
    come_back(api, "tiktok", state=new, code="codigo-bom")
    assert networks.requests == []
    assert "10 minutos" in network(api, "tiktok")["last_attempt"]["message"]


@pytest.mark.parametrize(
    ("failure", "message"),
    [
        ((500, b"{}"), "problemas"),
        ((200, b"<html>"), "inesperado"),
        ((200, b"[]"), "inesperado"),
        ((200, b"{}"), "inesperado"),
        ((200, b"x" * (1024 * 1024 + 1)), "inesperado"),
        ((302, b"{}"), "recusou"),
    ],
)
@pytest.mark.parametrize("key", ["instagram", "tiktok"])
def test_strange_answers_are_contained(api, networks, key, failure, message):
    networks.failure = failure
    result = connect(api, networks, key)
    assert message in result["last_attempt"]["message"]
    assert result["connections"] == []
    # Redirecionamento não é seguido: levaria os segredos para outro endereço.
    assert not any("roubado" in path for path in networks.paths())


def test_slow_or_missing_platform(api, networks, monkeypatch):
    monkeypatch.setattr(client, "TIMEOUT_SECONDS", 0.2)
    networks.delay = 0.6
    message = connect(api, networks, "tiktok")["last_attempt"]["message"]
    assert "Sem conexão" in message
    monkeypatch.setattr(tiktok, "API", "http://127.0.0.1:9")
    assert "Sem conexão" in connect(api, networks, "tiktok")["last_attempt"]["message"]


def test_wrong_app_secret_is_not_an_invalid_account(api, networks, monkeypatch):
    connection = connect(api, networks, "instagram")["connections"][0]
    monkeypatch.setattr(get_settings(), "meta_app_secret", SecretStr("outra"))
    assert api.post(f"{URL}/{connection['id']}/check").status_code == 502
    assert network(api, "instagram")["connections"][0]["state"] == "connected"


# --- validade ---


def check(api, connection, status=200):
    response = api.post(f"{URL}/{connection['id']}/check")
    assert response.status_code == status, response.text
    return response.json()


def test_states(api, networks):
    [connection] = connect(api, networks, "instagram")["connections"]

    def state_after(sql):
        change(f"UPDATE social_connections SET {sql}")
        return network(api, "instagram")["connections"][0]["state"]

    assert state_after("expires_at = now() + interval '6 days'") == "expiring"
    assert state_after("expires_at = now() - interval '1 minute'") == "expired"
    assert state_after("expires_at = NULL") == "connected"
    networks.meta_scopes.remove("instagram_content_publish")
    result = check(api, connection)
    assert result["state"] == "missing_permission"
    assert result["missing_permissions"] == ["Publicar na conta, quando você autorizar"]


def test_instagram_limit_is_the_nearest_date(api, networks):
    networks.page_expires = int(time.time()) + 5 * 86400
    [connection] = connect(api, networks, "instagram")["connections"]
    assert connection["state"] == "expiring"
    limit = datetime.fromisoformat(connection["expires_at"])
    assert abs(limit - datetime.now(UTC) - timedelta(days=5)) < timedelta(minutes=1)


def test_invalid_access_is_erased(api, networks):
    [connection] = connect(api, networks, "instagram")["connections"]
    networks.page_valid = False
    assert check(api, connection)["state"] == "revoked"
    [row] = rows("SELECT * FROM social_connections")
    assert row["access_token"] is None
    check(api, connection, status=409)
    actions = [e["action"] for e in api.get("/api/v1/history").json()["items"]]
    assert actions[0] == "revoked"


def test_tiktok_renews_before_the_end_and_keeps_the_new_pair(api, networks):
    networks.expires_in = 60
    [connection] = connect(api, networks, "tiktok")["connections"]
    networks.expires_in = 86400
    assert check(api, connection)["state"] == "connected"
    assert networks.generation == 2
    # O acesso novo ainda vale: não renova de novo.
    check(api, connection)
    assert networks.generation == 2


def test_tiktok_renews_when_refused_early_and_gives_up_when_it_cannot(api, networks):
    [connection] = connect(api, networks, "tiktok")["connections"]
    networks.access_valid = False
    assert check(api, connection)["state"] == "connected"
    assert networks.generation == 2
    networks.access_valid = networks.refresh_valid = False
    assert check(api, connection)["state"] == "revoked"


def test_two_checks_at_once_renew_only_once(api, networks):
    networks.expires_in = 60
    [connection] = connect(api, networks, "tiktok")["connections"]
    networks.expires_in, networks.delay = 86400, 0.1
    results = []
    threads = [
        threading.Thread(target=lambda: results.append(check(api, connection)["state"]))
        for _ in range(3)
    ]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert results == ["connected"] * 3
    assert networks.generation == 2


def test_platform_failure_does_not_lose_the_account(api, networks):
    [connection] = connect(api, networks, "tiktok")["connections"]
    networks.failure = (503, b"")
    check(api, connection, status=502)
    networks.failure = None
    assert check(api, connection)["state"] == "connected"


# --- desconexão ---


def disconnect(api, connection):
    response = api.delete(f"{URL}/{connection['id']}")
    assert response.status_code == 200, response.text
    return response.json()


@pytest.mark.parametrize("key", ["instagram", "tiktok"])
def test_disconnect_revokes_and_erases(api, networks, key):
    [connection] = connect(api, networks, key)["connections"]
    assert disconnect(api, connection)["revoked"] is True
    assert networks.revoked == [{"instagram": "meta", "tiktok": "acesso-1"}[key]]
    [row] = rows("SELECT * FROM social_connections")
    assert (row["status"], row["access_token"], row["refresh_token"]) == (
        "disconnected",
        None,
        None,
    )
    assert network(api, key)["connections"] == []
    assert api.delete(f"{URL}/{connection['id']}").status_code == 404
    # Conectar de novo reaproveita o registro.
    assert connect(api, networks, key)["connections"][0]["id"] == connection["id"]


def test_disconnect_works_even_if_the_platform_does_not_answer(api, networks):
    [connection] = connect(api, networks, "tiktok")["connections"]
    networks.failure = (500, b"")
    result = disconnect(api, connection)
    assert result["revoked"] is False and "não confirmou" in result["message"]
    assert rows("SELECT access_token FROM social_connections")[0]["access_token"] is None


def test_shared_authorization_is_revoked_with_the_last_account(api, networks):
    networks.pages.append(("17842", "outra_loja"))
    first, second = connect(api, networks, "instagram")["connections"]
    assert disconnect(api, first)["revoked"] is False
    assert networks.revoked == []
    assert disconnect(api, second)["revoked"] is True
    assert networks.revoked == ["meta"]


# --- cifra e registros ---


def test_changed_key_is_explained_and_does_not_erase(api, networks, monkeypatch):
    [connection] = connect(api, networks, "tiktok")["connections"]
    monkeypatch.setattr(get_settings(), "connections_key", SecretStr("cd" * 32))
    assert "chave" in check(api, connection, status=409)["detail"]
    monkeypatch.setattr(get_settings(), "connections_key", SecretStr(KEY))
    assert check(api, connection)["state"] == "connected"
    monkeypatch.setattr(get_settings(), "connections_key", SecretStr("cd" * 32))
    assert disconnect(api, connection)["revoked"] is False


def test_sealed_value_only_opens_in_its_place(networks):
    sealed = vault.encrypt("acesso", "a:access")
    assert sealed != vault.encrypt("acesso", "a:access")
    assert vault.decrypt(sealed, "a:access") == "acesso"
    for value, purpose in ((sealed, "b:access"), (sealed[:-6] + "AAAA==", "a:access"), ("x", "")):
        with pytest.raises(vault.VaultError):
            vault.decrypt(value, purpose)


def test_logs_have_no_secrets(api, networks, caplog):
    caplog.set_level(logging.DEBUG)
    connection = connect(api, networks, "tiktok")["connections"][0]
    connect(api, networks, "instagram")
    networks.failure = (400, b'{"error": "x", "error_description": "acesso-1"}')
    check(api, connection, status=502)
    app_logs = "\n".join(r.getMessage() for r in caplog.records if r.name.startswith("app"))
    assert "oauth_fim" in app_logs
    for secret in ("codigo-bom", "acesso-", "renova-", "pagina-", META_SECRET, TIKTOK_SECRET, KEY):
        assert secret not in app_logs


def test_access_log_hides_the_login_code():
    path = "/api/v1/connections/tiktok/callback?code=segredo&state=x"
    record = logging.LogRecord("a", 20, "", 0, "%s %s %d", ("GET", path, 200), None)
    assert _HideLoginCodes().filter(record)
    assert record.getMessage() == "GET /api/v1/connections/tiktok/callback 200"


def test_settings_do_not_print_secrets(networks):
    shown = repr(get_settings())
    assert not any(secret in shown for secret in (META_SECRET, TIKTOK_SECRET, KEY))


def test_database_refuses_open_tokens_and_deletion(api, networks):
    connect(api, networks, "tiktok")
    for sql, error in (
        ("UPDATE social_connections SET access_token = 'aberto'", IntegrityError),
        ("UPDATE social_connections SET status = 'disconnected'", IntegrityError),
        ("DELETE FROM social_connections", ProgrammingError),
        ("DELETE FROM oauth_attempts", ProgrammingError),
    ):
        with pytest.raises(error):
            change(sql)


def test_migration_goes_back_and_forth(api, networks, make_product):
    product = make_product()
    connect(api, networks, "tiktok")
    try:
        result = run_alembic("downgrade", "0009")
        assert result.returncode == 0, result.stderr
        assert rows("SELECT id FROM change_events WHERE entity_type = 'connection'") == []
        assert len(rows("SELECT id FROM products")) == 1
    finally:
        assert run_alembic("upgrade", "head").returncode == 0
    assert api.get(f"/api/v1/products/{product['id']}").status_code == 200
    assert network(api, "tiktok")["connections"] == []
