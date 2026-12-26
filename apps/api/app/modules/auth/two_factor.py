"""Verificação em duas etapas: ativar, conferir, recuperar e desligar."""

import hashlib
import json
import secrets
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime

from redis import Redis
from sqlalchemy import delete, func, or_, select, update
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import ConflictError, FieldError
from app.core.vault import Vault, VaultError
from app.modules.auth import totp
from app.modules.auth.models import AdminRecoveryCode, AdminSession, AdminUser
from app.modules.auth.passwords import verify_password
from app.modules.history.service import Action, EntityType, diff, record

CHALLENGE_SECONDS = 300
CHALLENGE_ATTEMPTS = 5
LABEL = "Verificação em duas etapas"
WRONG_CODE = (
    "Código inválido ou já usado. Espere o próximo e confira se a hora do celular e a do"
    " computador estão certas."
)
NO_KEY = (
    "Falta a chave que protege a verificação em duas etapas (TOTP_ENCRYPTION_KEY, no .env)."
    " Rode o setup.ps1 ou, na VPS, gerar-env.sh --completar, e suba o sistema de novo."
)
_vault = Vault(lambda: get_settings().totp_encryption_key)


class ChallengeGoneError(Exception):
    """A senha foi aceita há tempo demais, ou houve erros demais no código."""


# --- segunda etapa do login ---


@dataclass(frozen=True)
class Challenge:
    key: str
    admin_id: uuid.UUID
    password_mark: str


def _challenge_key(token: str) -> str:
    return f"login:desafio:{hashlib.sha256(token.encode()).hexdigest()}"


def _password_mark(admin: AdminUser) -> str:
    return hashlib.sha256(admin.password_hash.encode()).hexdigest()


def open_challenge(redis: Redis, admin: AdminUser) -> str:
    token = secrets.token_urlsafe(32)
    value = json.dumps({"admin": str(admin.id), "password": _password_mark(admin)})
    redis.set(_challenge_key(token), value, ex=CHALLENGE_SECONDS)
    return token


def take_attempt(redis: Redis, db: Session, token: str) -> tuple[Challenge, AdminUser]:
    """Conta a tentativa antes de conferir, para que chamadas paralelas não burlem o limite."""
    key = _challenge_key(token)
    with redis.pipeline(transaction=True) as pipe:
        pipe.get(key)
        pipe.set(f"{key}:erros", 0, ex=CHALLENGE_SECONDS, nx=True)
        pipe.incr(f"{key}:erros")
        stored, _, attempts = pipe.execute()
    if stored is None or attempts > CHALLENGE_ATTEMPTS:
        redis.delete(key)
        raise ChallengeGoneError
    data = json.loads(stored)
    challenge = Challenge(key, uuid.UUID(data["admin"]), data["password"])
    admin = db.get(AdminUser, challenge.admin_id, populate_existing=True)
    # Senha trocada ou verificação desligada no meio do caminho: começa de novo.
    if (
        admin is None
        or admin.totp_enabled_at is None
        or not secrets.compare_digest(_password_mark(admin), challenge.password_mark)
    ):
        redis.delete(key)
        raise ChallengeGoneError
    return challenge, admin


def close_challenge(redis: Redis, challenge: Challenge) -> None:
    """Só uma chamada fecha o desafio; a outra, simultânea, recomeça."""
    if not redis.delete(challenge.key):
        raise ChallengeGoneError


def check_code(db: Session, admin: AdminUser, code: str) -> bool:
    """Aceita o código do aplicativo ou um de recuperação. Cada um vale uma vez só.

    Não grava: quem chama confirma junto com o que o código libera.
    """
    code = totp.normalize(code)
    if totp.CODE.fullmatch(code):
        return _use_app_code(db, admin, code)
    if totp.RECOVERY.fullmatch(code):
        return _use_recovery_code(db, admin, code)
    return False


def _use_app_code(db: Session, admin: AdminUser, code: str) -> bool:
    try:
        secret = _vault.decrypt(admin.totp_secret, f"totp:{admin.id}")
    except VaultError as exc:
        raise ConflictError(
            "A chave que protege a verificação mudou (TOTP_ENCRYPTION_KEY, no .env). Volte a"
            " chave antiga ou use um código de recuperação."
        ) from exc
    step = totp.matching_step(secret, code)
    if step is None:
        return False
    used = db.execute(
        update(AdminUser)
        .where(
            AdminUser.id == admin.id,
            or_(AdminUser.totp_last_step.is_(None), AdminUser.totp_last_step < step),
        )
        .values(totp_last_step=step)
        .execution_options(synchronize_session=False)
    )
    return used.rowcount == 1


def _use_recovery_code(db: Session, admin: AdminUser, code: str) -> bool:
    before = recovery_left(db, admin)
    used = db.execute(
        delete(AdminRecoveryCode).where(
            AdminRecoveryCode.admin_id == admin.id,
            AdminRecoveryCode.code_hash == totp.recovery_hash(code),
        )
    )
    if used.rowcount != 1:
        return False
    changes = diff({"recovery_left": str(before)}, {"recovery_left": str(before - 1)})
    _record(db, admin, Action.UPDATED, changes)
    return True


# --- ajustes no painel ---


def recovery_left(db: Session, admin: AdminUser) -> int:
    query = select(func.count()).select_from(AdminRecoveryCode)
    return db.scalar(query.where(AdminRecoveryCode.admin_id == admin.id))


def status(db: Session, admin: AdminUser) -> dict:
    return {
        "enabled": admin.totp_enabled_at is not None,
        "enabled_at": admin.totp_enabled_at,
        "recovery_left": recovery_left(db, admin),
        "unavailable_reason": None if _vault.key_is_valid() else NO_KEY,
    }


def _record(db: Session, admin: AdminUser, action: Action, changes: dict | None = None) -> None:
    record(db, admin, EntityType.SECURITY, admin.id, LABEL, action, changes=changes)


def _locked(db: Session, admin: AdminUser) -> AdminUser:
    return db.scalar(
        select(AdminUser)
        .where(AdminUser.id == admin.id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )


def _require_password(admin: AdminUser, password: str) -> None:
    if not verify_password(admin.password_hash, password):
        raise FieldError("password", "Senha incorreta.")


def _require_code(db: Session, admin: AdminUser, code: str) -> None:
    if not check_code(db, admin, code):
        raise FieldError("code", WRONG_CODE)


def _renew_recovery_codes(db: Session, admin: AdminUser) -> list[str]:
    codes = totp.new_recovery_codes()
    db.execute(delete(AdminRecoveryCode).where(AdminRecoveryCode.admin_id == admin.id))
    db.add_all(
        AdminRecoveryCode(admin_id=admin.id, code_hash=totp.recovery_hash(code)) for code in codes
    )
    return codes


def set_up(db: Session, admin: AdminUser, password: str) -> dict:
    """Cria a chave, ainda sem efeito: só passa a valer depois de um código certo."""
    admin = _locked(db, admin)
    if admin.totp_enabled_at is not None:
        raise ConflictError("A verificação em duas etapas já está ativa.")
    if not _vault.key_is_valid():
        raise ConflictError(NO_KEY)
    _require_password(admin, password)
    secret = totp.new_secret()
    admin.totp_secret = _vault.encrypt(secret, f"totp:{admin.id}")
    admin.totp_last_step = None
    db.commit()
    return {"secret": secret, "qr_code": totp.qr_code(secret, admin.email)}


def enable(db: Session, admin: AdminUser, code: str, session_hash: str) -> list[str]:
    admin = _locked(db, admin)
    if admin.totp_enabled_at is not None or admin.totp_secret is None:
        raise ConflictError("A situação mudou. Recarregue a página.")
    _require_code(db, admin, code)
    admin.totp_enabled_at = datetime.now(UTC)
    codes = _renew_recovery_codes(db, admin)
    # Quem entrou antes só com a senha sai; esta sessão acaba de provar que tem o celular.
    db.execute(
        delete(AdminSession).where(
            AdminSession.admin_id == admin.id, AdminSession.token_hash != session_hash
        )
    )
    _record(db, admin, Action.CREATED)
    db.commit()
    return codes


def _confirmed(db: Session, admin: AdminUser, password: str, code: str) -> AdminUser:
    admin = _locked(db, admin)
    if admin.totp_enabled_at is None:
        raise ConflictError("A verificação em duas etapas não está ativa.")
    _require_password(admin, password)
    _require_code(db, admin, code)
    return admin


def renew_recovery_codes(db: Session, admin: AdminUser, password: str, code: str) -> list[str]:
    admin = _confirmed(db, admin, password, code)
    before = recovery_left(db, admin)
    codes = _renew_recovery_codes(db, admin)
    changes = diff({"recovery_left": str(before)}, {"recovery_left": str(len(codes))})
    _record(db, admin, Action.UPDATED, changes)
    db.commit()
    return codes


def _turn_off(db: Session, admin: AdminUser) -> None:
    admin.totp_secret = admin.totp_enabled_at = admin.totp_last_step = None
    db.execute(delete(AdminRecoveryCode).where(AdminRecoveryCode.admin_id == admin.id))
    _record(db, admin, Action.DELETED)


def disable(db: Session, admin: AdminUser, password: str, code: str) -> None:
    _turn_off(db, _confirmed(db, admin, password, code))
    db.commit()


def disable_from_terminal(db: Session) -> bool:
    """Para quem perdeu o celular e os códigos. Exige acesso à máquina. Encerra as sessões."""
    admin = db.scalar(select(AdminUser).with_for_update())
    if admin is None or admin.totp_enabled_at is None:
        return False
    _turn_off(db, admin)
    db.execute(delete(AdminSession).where(AdminSession.admin_id == admin.id))
    db.commit()
    return True
