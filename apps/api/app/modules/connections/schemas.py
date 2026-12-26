import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict


class ConnectRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    # A Página do Facebook está em um portfólio empresarial: pede uma permissão a mais.
    portfolio: bool = False


class ConnectStarted(BaseModel):
    url: str


class ConnectionOut(BaseModel):
    """Nunca inclui os acessos, nem cifrados."""

    id: uuid.UUID
    name: str
    state: Literal["connected", "expiring", "expired", "revoked", "missing_permission"]
    expires_at: datetime | None
    connected_at: datetime
    checked_at: datetime
    validated_at: datetime | None
    missing_permissions: list[str]


class AttemptOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    status: Literal["pending", "succeeded", "cancelled", "failed"]
    message: str | None
    created_at: datetime


class NetworkOut(BaseModel):
    key: str
    label: str
    permissions: list[str]
    validated: bool
    unavailable_reason: str | None
    # O endereço a cadastrar no aplicativo da rede.
    redirect_uri: str
    last_attempt: AttemptOut | None
    connections: list[ConnectionOut]


class Disconnected(BaseModel):
    # Falso: aqui o acesso foi apagado, mas a rede não confirmou a revogação.
    revoked: bool
    message: str
