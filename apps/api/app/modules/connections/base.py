"""O que uma rede social precisa oferecer para o painel conectar uma conta."""

import re
from dataclasses import dataclass, field
from datetime import datetime
from typing import Protocol


@dataclass(frozen=True)
class Tokens:
    access: str = field(repr=False)
    access_expires_at: datetime | None
    # Renova o acesso sem um novo login. Nem toda rede tem.
    refresh: str | None = field(default=None, repr=False)
    # Quando será preciso conectar de novo. Vazio: a rede não informou prazo.
    expires_at: datetime | None = None
    scopes: tuple[str, ...] = ()


@dataclass(frozen=True)
class Account:
    external_id: str
    name: str
    # Quem autorizou, na rede. Várias contas podem vir da mesma autorização.
    grantor_id: str
    tokens: Tokens


class Network(Protocol):
    key: str
    label: str
    # Permissão técnica e o que ela quer dizer.
    scopes: dict[str, str]
    # Vira True depois de um teste com conta real, autorizado pelo administrador.
    validated: bool

    def missing_settings(self) -> list[str]: ...

    def authorize_url(
        self, *, state: str, verifier: str, redirect_uri: str, portfolio: bool
    ) -> str: ...

    def connect(self, *, code: str, verifier: str, redirect_uri: str) -> list[Account]:
        """Troca o código da volta do login pelas contas autorizadas."""

    def inspect(self, external_id: str, tokens: Tokens) -> tuple[str, Tokens]:
        """Confirma na rede que o acesso vale; devolve o nome e os prazos atuais."""

    def renew(self, tokens: Tokens) -> Tokens: ...

    def revoke(self, grantor_id: str, tokens: Tokens) -> None: ...


def safe_code(value: object) -> str:
    """Código de erro da plataforma, sem nada que não pareça um código."""
    text = str(value)
    return text if re.fullmatch(r"[A-Za-z0-9_.-]{1,60}", text) else "desconhecido"
