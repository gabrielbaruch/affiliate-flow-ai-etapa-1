import os
import subprocess
import sys

import pytest
from redis import Redis
from sqlalchemy import create_engine, text
from sqlalchemy.exc import OperationalError, ProgrammingError

from app.core.config import REDIS_DB_APP, REDIS_DB_BROKER, REDIS_DB_RESULTS, get_settings
from app.core.database import get_engine
from app.modules.health.service import API_ROOT

ME = "/api/v1/auth/me"


def test_app_role_has_no_elevated_attributes(db):
    row = db.execute(
        text(
            "SELECT rolname, rolsuper, rolcreatedb, rolcreaterole, rolbypassrls"
            " FROM pg_roles WHERE rolname = current_user"
        )
    ).one()
    assert tuple(row) == ("affiliate_app", False, False, False, False)


@pytest.mark.parametrize(
    "statement",
    [
        "CREATE TABLE intruso (id int)",
        "DROP TABLE admin_sessions",
        "ALTER TABLE admin_users DROP CONSTRAINT ck_admin_users_singleton_true",
        "TRUNCATE admin_users CASCADE",
        "CREATE ROLE intruso",
        "SET ROLE affiliate_owner",
        "SELECT rolpassword FROM pg_authid",
    ],
)
def test_app_role_cannot_change_structure_or_escalate(statement):
    with get_engine().connect() as connection, pytest.raises(ProgrammingError) as error:
        connection.execute(text(statement))
    assert error.value.orig.sqlstate == "42501"  # insufficient_privilege


@pytest.mark.parametrize("database", ["postgres", "template1"])
def test_app_role_cannot_open_other_databases(database):
    engine = create_engine(get_settings().database_url.set(database=database))
    with pytest.raises(OperationalError, match="permission denied for database"):
        engine.connect()


def test_sessions_are_independent(new_client, admin, login):
    first, second, stranger = new_client(), new_client(), new_client()
    login(first)
    login(second)
    first.post("/api/v1/auth/logout")
    assert first.get(ME).status_code == 401
    assert second.get(ME).status_code == 200
    assert stranger.get(ME).status_code == 401


def test_redis_requires_password_and_separates_uses(client, login):
    settings = get_settings()
    with pytest.raises(Exception, match="(?i)auth"):
        Redis(host=settings.redis_host, port=settings.redis_port).ping()

    login(client)  # grava os contadores de tentativa
    sizes = {
        db: Redis.from_url(settings.redis_url(db)).dbsize()
        for db in (REDIS_DB_APP, REDIS_DB_BROKER, REDIS_DB_RESULTS)
    }
    assert sizes == {REDIS_DB_APP: 2, REDIS_DB_BROKER: 0, REDIS_DB_RESULTS: 0}


@pytest.mark.parametrize("override", [{"DB_NAME": "affiliate_flow"}, {"APP_ENV": "local"}])
def test_suite_refuses_to_run_outside_test_database(override):
    result = subprocess.run(
        [sys.executable, "-m", "pytest", "tests/test_startup.py"],
        cwd=API_ROOT,
        env=os.environ | override,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode != 0
    assert "banco terminado em _test" in result.stderr
    assert "passed" not in result.stdout
