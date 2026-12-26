from typing import Annotated

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.database import get_db, get_sessionmaker
from app.modules.auth.models import AdminUser
from app.modules.auth.service import resolve_session


def session_cookie(settings: Settings) -> str:
    """Com HTTPS, o prefixo __Host- impede que outro subdomínio grave este cookie."""
    return "__Host-affiliate_session" if settings.cookie_secure else "affiliate_session"


DbSession = Annotated[Session, Depends(get_db)]
AppSettings = Annotated[Settings, Depends(get_settings)]


def has_valid_session(request: Request) -> bool:
    """Consulta curta, usada antes de aceitar o corpo de um envio grande."""
    settings = get_settings()
    token = request.cookies.get(session_cookie(settings))
    if not token:
        return False
    with get_sessionmaker()() as db:
        return resolve_session(db, token, settings) is not None


def require_admin(request: Request, db: DbSession, settings: AppSettings) -> AdminUser:
    token = request.cookies.get(session_cookie(settings))
    admin = resolve_session(db, token, settings) if token else None
    if admin is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Não autenticado.")
    return admin


CurrentAdmin = Annotated[AdminUser, Depends(require_admin)]
