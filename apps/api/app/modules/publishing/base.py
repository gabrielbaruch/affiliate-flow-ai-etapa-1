"""O que uma rede precisa oferecer para receber um vídeo."""

import contextlib
import tempfile
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import BinaryIO, Literal, Protocol

from redis import RedisError

from app.core.redis import get_redis
from app.modules.connections.base import Tokens
from app.modules.publishing.schemas import PublishOptions

ALIVE_KEY = "publicador:vivo"
# Acima da espera mais longa por uma resposta de envio.
ALIVE_SECONDS = 180
ALIVE_FILE = Path(tempfile.gettempdir()) / "publicador-vivo"


@dataclass(frozen=True)
class Item:
    text: str
    size: int
    duration_ms: int
    mode: str
    options: PublishOptions


@dataclass(frozen=True)
class Started:
    remote_id: str
    upload_url: str = ""


@dataclass(frozen=True)
class Progress:
    # ready: recebido, só falta mandar publicar. inbox: rascunho no aplicativo da rede.
    state: Literal["working", "ready", "inbox", "published", "failed"]
    message: str | None = None
    media_id: str | None = None


class Publisher(Protocol):
    # Permissão que cada modo exige da conta.
    modes: dict[str, str]
    # O fim do envio já publica. Falso: há um passo separado para publicar.
    upload_publishes: bool
    max_bytes: int
    min_seconds: float
    max_seconds: float

    def start(self, account_id: str, tokens: Tokens, item: Item) -> Started:
        """Abre o envio. Sozinho não publica nada."""

    def upload(self, started: Started, tokens: Tokens, item: Item, content: BinaryIO) -> None: ...

    def follow(self, remote_id: str, tokens: Tokens) -> Progress: ...

    def release(self, account_id: str, tokens: Tokens, remote_id: str) -> str:
        """Publica o que foi enviado. Devolve o identificador na rede."""

    def permalink(self, media_id: str, tokens: Tokens) -> str | None: ...


class Watched:
    """Arquivo que avisa a cada leitura: mostra que o envio está vivo e deixa cancelar."""

    def __init__(self, content: BinaryIO, on_read: Callable[[], None]) -> None:
        self._content = content
        self._on_read = on_read

    def read(self, size: int = -1) -> bytes:
        self._on_read()
        return self._content.read(size)


def mark_alive() -> None:
    ALIVE_FILE.touch()
    # O painel só perde o aviso; a publicação não depende do Redis.
    with contextlib.suppress(RedisError):
        get_redis().set(ALIVE_KEY, "1", ex=ALIVE_SECONDS)


def mark_stopped() -> None:
    with contextlib.suppress(RedisError):
        get_redis().delete(ALIVE_KEY)


def is_alive() -> bool:
    try:
        return bool(get_redis().exists(ALIVE_KEY))
    except RedisError:
        return False
