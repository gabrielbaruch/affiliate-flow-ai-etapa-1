import logging
from collections.abc import Callable
from functools import lru_cache
from pathlib import Path

from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import text

from app.core.database import get_engine
from app.core.redis import get_redis

logger = logging.getLogger(__name__)
API_ROOT = Path(__file__).resolve().parents[3]


@lru_cache
def expected_revision() -> str | None:
    config = Config()
    config.set_main_option("script_location", str(API_ROOT / "alembic"))
    return ScriptDirectory.from_config(config).get_current_head()


def _check_database() -> bool:
    with get_engine().connect() as connection:
        return connection.scalar(text("SELECT 1")) == 1


def _check_migrations() -> bool:
    with get_engine().connect() as connection:
        current = connection.scalar(text("SELECT version_num FROM alembic_version"))
    return current == expected_revision()


def _check_redis() -> bool:
    return bool(get_redis().ping())


def _run(name: str, check: Callable[[], bool]) -> str:
    try:
        return "ok" if check() else "error"
    except Exception as exc:
        # O motivo vai para o log; a resposta pública só diz ok ou error.
        logger.error("health_falhou item=%s tipo=%s", name, type(exc).__name__)
        return "error"


def readiness() -> dict[str, str]:
    checks = {
        "database": _check_database,
        "migrations": _check_migrations,
        "redis": _check_redis,
    }
    return {name: _run(name, check) for name, check in checks.items()}
