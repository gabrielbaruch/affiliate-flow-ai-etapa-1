import base64
import io
import re
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime

import pytest
from pydantic import SecretStr
from sqlalchemy import func, select, text

from app import cli
from app.core.config import get_settings
from app.core.database import get_engine
from app.core.redis import get_redis
from app.modules.auth import totp, two_factor
from app.modules.auth.models import AdminRecoveryCode, AdminSession, AdminUser
from app.modules.history.models import ChangeEvent
from tests.conftest import ADMIN_EMAIL, ADMIN_PASSWORD, run_alembic

ME = "/api/v1/auth/me"
CODE = "/api/v1/auth/login/code"
BASE = "/api/v1/auth/two-factor"
NEW_PASSWORD = "outra-frase-bem-longa-77"


class Clock:
    now = 1_800_000_000

    def time(self):
        return self.now


@pytest.fixture(autouse=True)
def clock(monkeypatch):
    clock = Clock()
    monkeypatch.setattr(totp, "time", clock)
    monkeypatch.setattr(get_settings(), "totp_encryption_key", SecretStr("ab" * 32))
    return clock


class Phone:
    """O aplicativo autenticador."""

    def __init__(self, secret, clock):
        self.secret, self.clock = secret, clock

    def code(self, shift=0):
        return totp._code_at(self.secret, self.clock.now // 30 + shift).decode()

    def next(self):
        """Espera o próximo código: cada um vale uma vez."""
        self.clock.now += 30
        return self.code()


@pytest.fixture
def enabled(api, clock):
    """Ativa pelo painel. Devolve o celular e os códigos de recuperação."""
    setup = api.post(f"{BASE}/setup", json={"password": ADMIN_PASSWORD})
    assert setup.status_code == 200, setup.text
    phone = Phone(setup.json()["secret"], clock)
    response = api.post(f"{BASE}/enable", json={"code": phone.code()})
    assert response.status_code == 200, response.text
    return phone, response.json()["codes"]


@pytest.fixture
def started(new_client, login, enabled):
    """Outro navegador, que já acertou a senha."""

    def _started():
        other = new_client()
        assert login(other).status_code == 202
        return other

    return _started


def send(client, code):
    return client.post(CODE, json={"code": code})


# --- algoritmo ---


@pytest.mark.parametrize(
    ("moment", "expected"),
    [(59, "287082"), (1111111109, "081804"), (1234567890, "005924"), (20000000000, "353130")],
)
def test_codes_follow_the_standard(moment, expected):
    # Vetores do apêndice B da RFC 6238, com os 6 últimos dígitos.
    secret = base64.b32encode(b"12345678901234567890").decode()
    assert totp._code_at(secret, moment // 30).decode() == expected


# --- ativação ---


def test_without_two_factor_login_is_the_same(client, admin, login):
    response = login(client)
    assert response.status_code == 200
    assert response.json()["email"] == ADMIN_EMAIL
    status = client.get(BASE).json()
    assert status == {
        "enabled": False,
        "enabled_at": None,
        "recovery_left": 0,
        "unavailable_reason": None,
    }


def test_enabling_needs_password_and_code(api, new_client, login, clock):
    assert api.post(f"{BASE}/setup", json={"password": "errada"}).status_code == 422
    assert api.post(f"{BASE}/enable", json={"code": "123456"}).status_code == 409
    setup = api.post(f"{BASE}/setup", json={"password": ADMIN_PASSWORD}).json()
    assert setup["qr_code"].startswith("data:image/svg+xml;base64,")
    phone = Phone(setup["secret"], clock)
    wrong = api.post(f"{BASE}/enable", json={"code": phone.code(5)})
    assert wrong.status_code == 422
    # Ainda não vale: ninguém fica trancado do lado de fora por parar no meio.
    assert login(new_client()).status_code == 200
    assert api.post(f"{BASE}/enable", json={"code": phone.code()}).status_code == 200
    status = api.get(BASE).json()
    assert status["enabled"] and status["recovery_left"] == 10
    assert api.post(f"{BASE}/setup", json={"password": ADMIN_PASSWORD}).status_code == 409


def test_enabling_ends_the_other_sessions(api, new_client, login, clock):
    other = new_client()
    login(other)
    secret = api.post(f"{BASE}/setup", json={"password": ADMIN_PASSWORD}).json()["secret"]
    api.post(f"{BASE}/enable", json={"code": Phone(secret, clock).code()})
    assert other.get(ME).status_code == 401
    assert api.get(ME).status_code == 200


@pytest.mark.parametrize("key", ["", "curta", "zz" * 32])
def test_without_a_valid_key_it_cannot_be_enabled(api, monkeypatch, key):
    monkeypatch.setattr(get_settings(), "totp_encryption_key", SecretStr(key))
    assert "TOTP_ENCRYPTION_KEY" in api.get(BASE).json()["unavailable_reason"]
    assert api.post(f"{BASE}/setup", json={"password": ADMIN_PASSWORD}).status_code == 409


# --- login ---


def test_password_alone_opens_nothing(started, enabled):
    phone, _ = enabled
    other = started()
    assert other.get(ME).status_code == 401
    assert other.get("/api/v1/products").status_code == 401
    assert other.get(BASE).status_code == 401
    response = send(other, phone.next())
    assert response.status_code == 200 and response.json()["email"] == ADMIN_EMAIL
    assert other.get(ME).status_code == 200


def test_wrong_password_answers_the_same_as_before(new_client, login, enabled):
    response = login(new_client(), password="senha-errada-qualquer")
    assert response.status_code == 401
    assert response.json() == login(new_client(), email="x@example.com").json()


def test_code_without_password_is_refused(new_client, enabled):
    phone, _ = enabled
    other = new_client()
    assert send(other, phone.next()).status_code == 410
    other.cookies.set("affiliate_login", "inventado")
    assert send(other, phone.code()).status_code == 410


@pytest.mark.parametrize(("shift", "status"), [(-2, 401), (-1, 200), (0, 200), (1, 200), (2, 401)])
def test_tolerates_one_interval_of_clock_difference(started, enabled, clock, shift, status):
    phone, _ = enabled
    clock.now += 300
    assert send(started(), phone.code(shift)).status_code == status


def test_code_is_accepted_once(started, enabled):
    phone, _ = enabled
    code = phone.next()
    assert send(started(), code).status_code == 200
    assert send(started(), code).status_code == 401
    # Nem um código anterior ao último aceito.
    assert send(started(), phone.code(-1)).status_code == 401


def test_code_used_to_enable_does_not_log_in(started, enabled):
    phone, _ = enabled
    assert send(started(), phone.code()).status_code == 401


def test_simultaneous_logins_with_the_same_code(started, enabled):
    phone, _ = enabled
    browsers = [started() for _ in range(4)]
    code = phone.next()
    with ThreadPoolExecutor(4) as pool:
        results = list(pool.map(lambda browser: send(browser, code).status_code, browsers))
    assert sorted(results) == [200, 401, 401, 401]


def test_blocks_after_five_errors(started, enabled):
    phone, _ = enabled
    other = started()
    clock_code = phone.next()
    wrong = "000000" if clock_code != "000000" else "111111"
    assert [send(other, wrong).status_code for _ in range(5)] == [401] * 5
    assert send(other, clock_code).status_code == 410
    # O desafio morreu; com a senha de novo, o código certo entra.
    assert send(started(), clock_code).status_code == 200


def test_new_challenges_do_not_give_endless_attempts(new_client, login, enabled, monkeypatch):
    phone, _ = enabled
    monkeypatch.setattr(get_settings(), "login_max_attempts_per_email", 3)
    statuses = []
    for _ in range(3):
        other = new_client()
        assert login(other).status_code == 202
        statuses += [send(other, "ABCDEF").status_code for _ in range(3)]
    assert statuses == [401] * 6 + [429] * 3
    # E a senha certa, sem o código, não zera a contagem de tentativas.
    assert login(new_client()).status_code == 429


def test_challenge_expires(started, enabled):
    phone, _ = enabled
    other = started()
    keys = [key for key in get_redis().keys("login:desafio:*") if not key.endswith("erros")]
    assert len(keys) == 1
    assert 0 < get_redis().ttl(keys[0]) <= 300
    get_redis().delete(keys[0])
    assert send(other, phone.next()).status_code == 410


def test_password_changed_during_login(started, enabled, monkeypatch):
    phone, _ = enabled
    other = started()
    monkeypatch.setattr("sys.stdin", io.StringIO(NEW_PASSWORD + "\n"))
    cli.main(["reset-password", "--password-stdin"])
    assert send(other, phone.next()).status_code == 410


def test_challenge_cookie_flags(new_client, login, enabled, monkeypatch):
    cookie = login(new_client()).headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=strict" in cookie
    monkeypatch.setattr(get_settings(), "cookie_secure", True)
    cookie = login(new_client()).headers["set-cookie"]
    assert cookie.startswith("__Host-affiliate_login=") and "; Secure" in cookie


# --- recuperação ---


def test_recovery_code_works_once(started, enabled, db):
    _, codes = enabled
    # Aceita minúsculas e sem os traços.
    assert send(started(), codes[0].replace("-", "").lower()).status_code == 200
    assert send(started(), codes[0]).status_code == 401
    assert db.scalar(select(func.count()).select_from(AdminRecoveryCode)) == 9


def test_simultaneous_use_of_a_recovery_code(started, enabled):
    _, codes = enabled
    browsers = [started() for _ in range(3)]
    with ThreadPoolExecutor(3) as pool:
        results = list(pool.map(lambda browser: send(browser, codes[1]).status_code, browsers))
    assert sorted(results) == [200, 401, 401]


def test_new_recovery_codes_replace_the_old(api, started, enabled):
    phone, old = enabled
    url = f"{BASE}/recovery-codes"
    wrong = {"password": "errada", "code": phone.next()}
    assert api.post(url, json=wrong).status_code == 422
    response = api.post(url, json={"password": ADMIN_PASSWORD, "code": phone.code()})
    assert response.status_code == 200
    new = response.json()["codes"]
    assert len(set(new)) == 10 and not set(new) & set(old)
    assert send(started(), old[0]).status_code == 401
    assert send(started(), new[0]).status_code == 200


def test_disabling_needs_both_and_restores_the_simple_login(api, new_client, login, enabled):
    phone, _ = enabled
    url = f"{BASE}/disable"
    assert api.post(url, json={"password": ADMIN_PASSWORD, "code": "000"}).status_code == 422
    assert api.post(url, json={"password": "errada", "code": phone.next()}).status_code == 422
    body = {"password": ADMIN_PASSWORD, "code": phone.code()}
    assert api.post(url, json=body).status_code == 204
    assert login(new_client()).status_code == 200
    assert api.post(url, json=body).status_code == 409


def test_confirmations_are_limited(api, enabled):
    phone, _ = enabled
    body = {"password": "errada", "code": phone.next()}
    limit = get_settings().login_max_attempts_per_email
    statuses = [api.post(f"{BASE}/disable", json=body).status_code for _ in range(limit + 1)]
    assert statuses == [422] * limit + [429]


def test_terminal_disables_and_ends_sessions(api, new_client, login, enabled, monkeypatch, capsys):
    monkeypatch.setattr("builtins.input", lambda _: "não")
    with pytest.raises(SystemExit, match="Nada foi alterado"):
        cli.main(["disable-2fa"])
    assert api.get(BASE).json()["enabled"]
    monkeypatch.setattr("builtins.input", lambda _: "DESLIGAR")
    cli.main(["disable-2fa"])
    assert api.get(ME).status_code == 401
    assert login(new_client()).status_code == 200
    with pytest.raises(SystemExit, match="não está ativa"):
        cli.main(["disable-2fa"])


def test_password_reset_keeps_two_factor(new_client, login, enabled, monkeypatch):
    phone, _ = enabled
    monkeypatch.setattr("sys.stdin", io.StringIO(NEW_PASSWORD + "\n"))
    cli.main(["reset-password", "--password-stdin"])
    other = new_client()
    assert login(other, password=NEW_PASSWORD).status_code == 202
    assert send(other, phone.next()).status_code == 200


def test_lost_encryption_key_still_allows_recovery(started, enabled, monkeypatch):
    phone, codes = enabled
    monkeypatch.setattr(get_settings(), "totp_encryption_key", SecretStr("cd" * 32))
    other = started()
    refused = send(other, phone.next())
    assert refused.status_code == 409 and "TOTP_ENCRYPTION_KEY" in refused.json()["detail"]
    assert send(other, codes[0]).status_code == 200


# --- segredos, histórico e migração ---


def test_secrets_never_leave(api, started, enabled, db, caplog):
    caplog.set_level("DEBUG")
    phone, codes = enabled
    code = phone.next()
    assert send(started(), code).status_code == 200
    assert send(started(), codes[0]).status_code == 200
    stored = db.scalar(select(AdminUser.totp_secret))
    assert stored.startswith("v1.") and phone.secret not in stored
    hashes = list(db.scalars(select(AdminRecoveryCode.code_hash)))
    assert all(re.fullmatch(r"[0-9a-f]{64}", value) for value in hashes)
    history = api.get("/api/v1/history").text
    for secret in (phone.secret, *codes):
        assert secret not in history and secret not in api.get(BASE).text
        assert secret not in caplog.text
    assert f"code={code}" not in caplog.text


def test_invalid_code_is_not_echoed(started):
    response = send(started(), "x" * 41)
    assert response.status_code == 422 and "xxxx" not in response.text


def test_history_records_each_change(api, started, enabled, db):
    phone, codes = enabled
    send(started(), codes[0])
    api.post(f"{BASE}/disable", json={"password": ADMIN_PASSWORD, "code": phone.next()})
    rows = db.execute(
        select(ChangeEvent.action, ChangeEvent.changes)
        .where(ChangeEvent.entity_type == "security")
        .order_by(ChangeEvent.id)
    ).all()
    assert [row.action for row in rows] == ["created", "updated", "deleted"]
    assert rows[1].changes == {"recovery_left": {"from": "10", "to": "9"}}


def test_migration_keeps_the_account(api, new_client, login, enabled, db):
    before = db.execute(select(AdminUser.id, AdminUser.password_hash)).one()
    sessions = db.scalar(select(func.count()).select_from(AdminSession))
    db.rollback()
    try:
        result = run_alembic("downgrade", "0011")
        assert result.returncode == 0, result.stderr
        with get_engine().connect() as connection:
            row = connection.execute(text("SELECT id, password_hash FROM admin_users")).one()
            assert tuple(row) == tuple(before)
            events = "SELECT count(*) FROM change_events WHERE entity_type = 'security'"
            assert connection.scalar(text(events)) == 0
    finally:
        assert run_alembic("upgrade", "head").returncode == 0
    assert db.scalar(select(func.count()).select_from(AdminSession)) == sessions
    assert not api.get(BASE).json()["enabled"]
    assert login(new_client()).status_code == 200


def test_enabled_date_is_recorded(enabled, db):
    admin = db.scalar(select(AdminUser))
    assert abs((datetime.now(UTC) - admin.totp_enabled_at).total_seconds()) < 60
    assert two_factor.recovery_left(db, admin) == 10


def test_terminal_check_tells_whether_it_is_on(admin):
    with pytest.raises(SystemExit, match="não está ativa"):
        cli.main(["check-2fa"])


def test_terminal_check_passes_when_it_is_on(enabled, capsys):
    cli.main(["check-2fa"])
    assert "está ativa" in capsys.readouterr().out
