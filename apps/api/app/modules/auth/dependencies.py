from typing import Annotated

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.database import get_db
from app.modules.auth.models import AdminUser
from app.modules.auth.service import resolve_session

SESSION_COOKIE = "affiliate_session"

DbSession = Annotated[Session, Depends(get_db)]
AppSettings = Annotated[Settings, Depends(get_settings)]


def require_admin(request: Request, db: DbSession, settings: AppSettings) -> AdminUser:
    token = request.cookies.get(SESSION_COOKIE)
    admin = resolve_session(db, token, settings) if token else None
    if admin is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Não autenticado.")
    return admin


CurrentAdmin = Annotated[AdminUser, Depends(require_admin)]
