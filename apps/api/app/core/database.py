from collections.abc import Iterator
from contextlib import contextmanager
from functools import lru_cache

from sqlalchemy import Engine, MetaData, create_engine
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.core.config import get_settings
from app.core.errors import ConflictError


class Base(DeclarativeBase):
    # Nomes previsíveis de constraints mantêm as migrações reversíveis.
    metadata = MetaData(
        naming_convention={
            "ix": "ix_%(column_0_label)s",
            "uq": "uq_%(table_name)s_%(column_0_name)s",
            "ck": "ck_%(table_name)s_%(constraint_name)s",
            "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
            "pk": "pk_%(table_name)s",
        }
    )


@lru_cache
def get_engine() -> Engine:
    return create_engine(
        get_settings().database_url,
        pool_pre_ping=True,
        # Sem isso, um erro de SQL levaria os parâmetros (e-mail, hashes) para os logs.
        hide_parameters=True,
        connect_args={"connect_timeout": 3},
    )


@lru_cache
def get_sessionmaker() -> sessionmaker[Session]:
    return sessionmaker(get_engine(), expire_on_commit=False)


def get_db() -> Iterator[Session]:
    with get_sessionmaker()() as session:
        yield session


@contextmanager
def _integrity_as_conflict(db: Session, messages: dict[str, str]) -> Iterator[None]:
    """Violação de uma restrição listada vira ConflictError; as demais seguem como erro."""
    try:
        yield
    except IntegrityError as exc:
        db.rollback()
        message = messages.get(exc.orig.diag.constraint_name)
        if message is None:
            raise
        raise ConflictError(message) from exc


def flush_or_conflict(db: Session, messages: dict[str, str]) -> None:
    with _integrity_as_conflict(db, messages):
        db.flush()


def commit_or_conflict(db: Session, messages: dict[str, str]) -> None:
    with _integrity_as_conflict(db, messages):
        db.commit()
