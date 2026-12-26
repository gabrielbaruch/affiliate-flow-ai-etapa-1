import hashlib
import logging
import secrets
import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import ConflictError, NotFoundError, ProviderError
from app.modules.auth.models import AdminUser
from app.modules.connections import vault
from app.modules.connections.base import Account, Network, Tokens, safe_code
from app.modules.connections.client import AccessInvalidError, PlatformError
from app.modules.connections.meta import Instagram
from app.modules.connections.models import OAuthAttempt, SocialConnection
from app.modules.connections.tiktok import TikTok
from app.modules.history.service import Action, EntityType, record

logger = logging.getLogger(__name__)
NETWORKS: dict[str, Network] = {network.key: network for network in (Instagram(), TikTok())}
ATTEMPT_MINUTES = 10
WARN_DAYS = 7
# Renova antes do fim, para o acesso não vencer no meio de um uso.
RENEW_MARGIN = timedelta(minutes=5)
DENIED = {"access_denied", "user_denied"}
UNREADABLE = (
    "A chave que protege os acessos mudou (CONNECTIONS_KEY, no .env)."
    " Volte a chave antiga ou desconecte e conecte de novo."
)


def _hash(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def network_of(key: str) -> Network:
    if key not in NETWORKS:
        raise NotFoundError("Rede não encontrada.")
    return NETWORKS[key]


def redirect_uri(key: str) -> str:
    return f"{get_settings().origin_list[0]}/api/v1/connections/{key}/callback"


def unavailable_reason(network: Network) -> str | None:
    if missing := network.missing_settings():
        return f"Falta cadastrar o aplicativo da rede ({', '.join(missing)})."
    if not vault.key_is_valid():
        return "Falta a chave que protege os acessos (CONNECTIONS_KEY)."
    return None


# --- leitura ---


def _missing(network: Network, connection: SocialConnection) -> list[str]:
    return [label for scope, label in network.scopes.items() if scope not in connection.scopes]


def connection_state(network: Network, connection: SocialConnection) -> str:
    now = datetime.now(UTC)
    if connection.status == "revoked":
        return "revoked"
    if connection.expires_at and connection.expires_at <= now:
        return "expired"
    if _missing(network, connection):
        return "missing_permission"
    if connection.expires_at and connection.expires_at <= now + timedelta(days=WARN_DAYS):
        return "expiring"
    return "connected"


def connection_out(connection: SocialConnection) -> dict:
    network = NETWORKS[connection.network]
    return {
        "id": connection.id,
        "name": connection.name,
        "state": connection_state(network, connection),
        "expires_at": connection.expires_at,
        "connected_at": connection.connected_at,
        "checked_at": connection.checked_at,
        "validated_at": connection.validated_at,
        "missing_permissions": _missing(network, connection),
    }


def overview(db: Session) -> list[dict]:
    connections = db.scalars(
        select(SocialConnection)
        .where(SocialConnection.status != "disconnected")
        .order_by(SocialConnection.connected_at)
    ).all()
    result = []
    for network in NETWORKS.values():
        attempt = db.scalar(
            select(OAuthAttempt)
            .where(OAuthAttempt.network == network.key)
            .order_by(OAuthAttempt.created_at.desc())
            .limit(1)
        )
        result.append(
            {
                "key": network.key,
                "label": network.label,
                "permissions": list(network.scopes.values()),
                "validated": any(c.validated_at for c in connections if c.network == network.key),
                "unavailable_reason": unavailable_reason(network),
                "redirect_uri": redirect_uri(network.key),
                "last_attempt": attempt,
                "connections": [connection_out(c) for c in connections if c.network == network.key],
            }
        )
    return result


# --- conexão ---


def start(db: Session, admin: AdminUser, key: str, *, portfolio: bool) -> tuple[str, str]:
    """Devolve o endereço do login da rede e a marca a guardar neste navegador."""
    network = network_of(key)
    if reason := unavailable_reason(network):
        raise ConflictError(reason)
    now = datetime.now(UTC)
    db.execute(
        update(OAuthAttempt)
        .where(OAuthAttempt.network == key, OAuthAttempt.status == "pending")
        .values(
            status="failed",
            code_verifier=None,
            finished_at=now,
            message="Uma nova tentativa foi iniciada.",
        )
    )
    state, browser, verifier = (secrets.token_urlsafe(48) for _ in range(3))
    attempt_id = uuid.uuid4()
    db.add(
        OAuthAttempt(
            id=attempt_id,
            network=key,
            actor_id=admin.id,
            state_hash=_hash(state),
            browser_hash=_hash(browser),
            code_verifier=vault.encrypt(verifier, f"oauth:{attempt_id}"),
            status="pending",
            created_at=now,
            expires_at=now + timedelta(minutes=ATTEMPT_MINUTES),
        )
    )
    db.commit()
    url = network.authorize_url(
        state=state, verifier=verifier, redirect_uri=redirect_uri(key), portfolio=portfolio
    )
    return url, browser


def finish(
    db: Session, key: str, *, state: str, browser: str, code: str | None, error: str | None
) -> bool:
    """Volta do login. Chega sem sessão: quem prova a origem é a tentativa aberta.

    Devolve se a volta era de uma tentativa em andamento neste navegador.
    """
    network = network_of(key)
    attempt = db.scalar(
        select(OAuthAttempt)
        .where(
            OAuthAttempt.state_hash == _hash(state),
            OAuthAttempt.network == key,
            OAuthAttempt.status == "pending",
        )
        .with_for_update()
    )
    if attempt is None or not secrets.compare_digest(attempt.browser_hash, _hash(browser)):
        logger.warning("oauth_volta_desconhecida rede=%s", key)
        return False
    sealed, expired = attempt.code_verifier, attempt.expires_at <= datetime.now(UTC)
    # Consome a tentativa antes de chamar a rede: se o sistema cair no meio, ela não reabre.
    _close(attempt, "failed", "A conexão foi interrompida. Tente de novo.")
    db.commit()

    if expired:
        _close(attempt, "failed", "O login demorou mais de 10 minutos. Tente de novo.")
    elif error in DENIED:
        _close(attempt, "cancelled", "Você cancelou a conexão.")
    elif error or not code:
        _close(attempt, "failed", f"A rede devolveu um erro (código {safe_code(error)}).")
    else:
        try:
            verifier = vault.decrypt(sealed, f"oauth:{attempt.id}")
            accounts = network.connect(code=code, verifier=verifier, redirect_uri=redirect_uri(key))
        except PlatformError as exc:
            _close(attempt, "failed", str(exc))
        except vault.VaultError:
            _close(attempt, "failed", UNREADABLE)
        except (KeyError, TypeError, ValueError, AttributeError) as exc:
            logger.warning("oauth_resposta_incompleta rede=%s tipo=%s", key, type(exc).__name__)
            _close(attempt, "failed", "A rede respondeu de um jeito inesperado.")
        else:
            admin = db.get_one(AdminUser, attempt.actor_id)
            for account in accounts:
                _save(db, admin, network, account)
            _close(attempt, "succeeded", None)
    logger.info("oauth_fim rede=%s situacao=%s", key, attempt.status)
    db.commit()
    return True


def _close(attempt: OAuthAttempt, status: str, message: str | None) -> None:
    attempt.status = status
    attempt.message = message
    attempt.code_verifier = None
    attempt.finished_at = datetime.now(UTC)


def _save(db: Session, admin: AdminUser, network: Network, account: Account) -> None:
    connection = db.scalar(
        select(SocialConnection)
        .where(
            SocialConnection.network == network.key,
            SocialConnection.external_id == account.external_id,
        )
        .with_for_update()
    )
    returning = connection is not None and connection.status != "disconnected"
    if connection is None:
        connection = SocialConnection(
            id=uuid.uuid4(), network=network.key, external_id=account.external_id
        )
        db.add(connection)
    connection.name = account.name[:200]
    connection.grantor_id = account.grantor_id
    connection.connected_at = datetime.now(UTC)
    _store(connection, account.tokens)
    action = Action.UPDATED if returning else Action.CREATED
    _record(db, admin, connection, action)


def _record(db: Session, admin: AdminUser, connection: SocialConnection, action: Action) -> None:
    label = f"{NETWORKS[connection.network].label}: {connection.name}"
    record(db, admin, EntityType.CONNECTION, connection.id, label, action)


# --- acessos ---


def _store(connection: SocialConnection, tokens: Tokens) -> None:
    connection.status = "active"
    connection.access_token = vault.encrypt(tokens.access, f"{connection.id}:access")
    connection.refresh_token = (
        vault.encrypt(tokens.refresh, f"{connection.id}:refresh") if tokens.refresh else None
    )
    connection.access_expires_at = tokens.access_expires_at
    connection.expires_at = tokens.expires_at
    connection.scopes = list(tokens.scopes)
    connection.checked_at = datetime.now(UTC)


def _open(connection: SocialConnection) -> Tokens:
    return Tokens(
        access=vault.decrypt(connection.access_token, f"{connection.id}:access"),
        access_expires_at=connection.access_expires_at,
        refresh=vault.decrypt(connection.refresh_token, f"{connection.id}:refresh")
        if connection.refresh_token
        else None,
        expires_at=connection.expires_at,
        scopes=tuple(connection.scopes),
    )


def _erase(connection: SocialConnection, status: str) -> None:
    connection.status = status
    connection.access_token = connection.refresh_token = None
    connection.access_expires_at = connection.expires_at = None


def _locked(db: Session, connection_id: uuid.UUID) -> SocialConnection:
    """A trava impede duas renovações ao mesmo tempo: a segunda usaria um acesso já trocado."""
    connection = db.scalar(
        select(SocialConnection)
        .where(SocialConnection.id == connection_id, SocialConnection.status != "disconnected")
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if connection is None:
        raise NotFoundError("Conexão não encontrada.")
    return connection


def _renew(db: Session, connection: SocialConnection, tokens: Tokens) -> Tokens:
    """Grava logo depois de renovar: o acesso anterior pode deixar de valer na hora."""
    tokens = NETWORKS[connection.network].renew(tokens)
    _store(connection, tokens)
    db.commit()
    return tokens


def _needs_renewal(tokens: Tokens) -> bool:
    limit = tokens.access_expires_at
    return limit is not None and limit <= datetime.now(UTC) + RENEW_MARGIN


def access(db: Session, connection_id: uuid.UUID) -> tuple[str, Tokens]:
    """Conta e acesso prontos para uso, renovado quando preciso. Solta a trava antes de voltar."""
    connection = _locked(db, connection_id)
    if connection.status != "active":
        raise AccessInvalidError("A conta não está mais conectada.")
    if reason := unavailable_reason(NETWORKS[connection.network]):
        raise PlatformError(reason)
    try:
        tokens = _open(connection)
    except vault.VaultError as exc:
        raise PlatformError(UNREADABLE) from exc
    external_id = connection.external_id
    if tokens.refresh and _needs_renewal(tokens):
        tokens = _renew(db, connection, tokens)
    db.commit()
    return external_id, tokens


def check(db: Session, admin: AdminUser, connection_id: uuid.UUID) -> SocialConnection:
    """Pergunta à rede se o acesso ainda vale, renovando quando ela permite."""
    connection = _locked(db, connection_id)
    network = NETWORKS[connection.network]
    if connection.status == "revoked":
        raise ConflictError("Este acesso não vale mais. Conecte a conta de novo.")
    if reason := unavailable_reason(network):
        raise ConflictError(reason)
    try:
        tokens = _open(connection)
        due = _needs_renewal(tokens)
        if due and tokens.refresh:
            tokens = _renew(db, connection, tokens)
            connection = _locked(db, connection_id)
        try:
            name, tokens = network.inspect(connection.external_id, tokens)
        except AccessInvalidError:
            if tokens.refresh is None or due:
                raise
            tokens = _renew(db, connection, tokens)
            connection = _locked(db, connection_id)
            name, tokens = network.inspect(connection.external_id, tokens)
    except AccessInvalidError:
        _erase(connection, "revoked")
        connection.checked_at = datetime.now(UTC)
        _record(db, admin, connection, Action.REVOKED)
    except vault.VaultError as exc:
        raise ConflictError(UNREADABLE) from exc
    except PlatformError as exc:
        raise ProviderError(str(exc)) from exc
    except (KeyError, TypeError, ValueError, AttributeError) as exc:
        raise ProviderError("A rede respondeu de um jeito inesperado.") from exc
    else:
        connection.name = name[:200]
        _store(connection, tokens)
    db.commit()
    return connection


def disconnect(db: Session, admin: AdminUser, connection_id: uuid.UUID) -> dict:
    """Apaga o acesso aqui sempre, mesmo que a rede não responda."""
    connection = _locked(db, connection_id)
    network = NETWORKS[connection.network]
    shared = db.scalar(
        select(SocialConnection.id)
        .where(
            SocialConnection.network == connection.network,
            SocialConnection.grantor_id == connection.grantor_id,
            SocialConnection.status == "active",
            SocialConnection.id != connection.id,
        )
        .limit(1)
    )
    revoked = connection.status == "revoked"
    message = "Conta desconectada."
    if shared and not revoked:
        message = (
            "Conta desconectada daqui. A autorização na rede continua, porque outra conta"
            " conectada depende dela; será revogada junto com a última."
        )
    elif not revoked:
        try:
            network.revoke(connection.grantor_id, _open(connection))
            revoked = True
        except AccessInvalidError:
            revoked = True
        except (PlatformError, vault.VaultError):
            message = (
                "O acesso foi apagado daqui, mas a rede não confirmou a revogação."
                f" Remova o aplicativo também nas configurações da sua conta ({network.label})."
            )
    _erase(connection, "disconnected")
    connection.validated_at = None
    _record(db, admin, connection, Action.DELETED)
    db.commit()
    return {"revoked": revoked, "message": message}
