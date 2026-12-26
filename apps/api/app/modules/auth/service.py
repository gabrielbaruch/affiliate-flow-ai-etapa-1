import hashlib
import secrets
from datetime import UTC, datetime, timedelta

from sqlalchemy import delete, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.modules.auth.models import AdminSession, AdminUser
from app.modules.auth.passwords import hash_password, needs_rehash, verify_password

# Evita uma escrita no banco a cada requisição só para registrar atividade.
LAST_SEEN_RESOLUTION = timedelta(minutes=1)


class AdminAlreadyExistsError(Exception):
    pass


class AdminNotFoundError(Exception):
    pass


def normalize_email(email: str) -> str:
    return email.strip().lower()


def _hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def create_admin(db: Session, email: str, password: str) -> AdminUser:
    if db.scalar(select(AdminUser.id)) is not None:
        raise AdminAlreadyExistsError
    admin = AdminUser(email=normalize_email(email), password_hash=hash_password(password))
    db.add(admin)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise AdminAlreadyExistsError from exc
    return admin


def reset_password(db: Session, password: str) -> AdminUser:
    """Troca a senha e encerra todas as sessões abertas."""
    admin = db.scalar(select(AdminUser).with_for_update())
    if admin is None:
        raise AdminNotFoundError
    admin.password_hash = hash_password(password)
    db.execute(delete(AdminSession).where(AdminSession.admin_id == admin.id))
    db.commit()
    return admin


def authenticate(db: Session, email: str, password: str) -> AdminUser | None:
    admin = db.scalar(select(AdminUser).where(AdminUser.email == normalize_email(email)))
    if not verify_password(admin.password_hash if admin else None, password):
        return None
    if needs_rehash(admin.password_hash):
        admin.password_hash = hash_password(password)
    return admin


def open_session(db: Session, admin: AdminUser, settings: Settings) -> str:
    token = secrets.token_urlsafe(32)
    now = datetime.now(UTC)
    db.add(
        AdminSession(
            admin_id=admin.id,
            token_hash=_hash_token(token),
            created_at=now,
            last_seen_at=now,
            expires_at=now + timedelta(hours=settings.session_absolute_hours),
        )
    )
    db.commit()
    return token


def resolve_session(db: Session, token: str, settings: Settings) -> AdminUser | None:
    session = db.scalar(select(AdminSession).where(AdminSession.token_hash == _hash_token(token)))
    if session is None:
        return None
    now = datetime.now(UTC)
    idle_limit = timedelta(minutes=settings.session_idle_minutes)
    if now >= session.expires_at or now - session.last_seen_at >= idle_limit:
        return None
    admin = session.admin
    if now - session.last_seen_at >= LAST_SEEN_RESOLUTION:
        session.last_seen_at = now
        db.commit()
    return admin


def close_session(db: Session, token: str) -> None:
    db.execute(delete(AdminSession).where(AdminSession.token_hash == _hash_token(token)))
    db.commit()


def purge_expired_sessions(db: Session, settings: Settings) -> int:
    now = datetime.now(UTC)
    idle_cutoff = now - timedelta(minutes=settings.session_idle_minutes)
    result = db.execute(
        delete(AdminSession).where(
            or_(AdminSession.expires_at <= now, AdminSession.last_seen_at <= idle_cutoff)
        )
    )
    db.commit()
    return result.rowcount
