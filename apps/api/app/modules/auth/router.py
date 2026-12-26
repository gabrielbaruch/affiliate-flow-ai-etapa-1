import logging
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from redis import Redis

from app.core.redis import get_redis
from app.modules.auth import service
from app.modules.auth.dependencies import AppSettings, CurrentAdmin, DbSession, session_cookie
from app.modules.auth.rate_limit import TooManyAttemptsError, clear_attempts, register_attempt
from app.modules.auth.schemas import AdminOut, LoginRequest

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/login", response_model=AdminOut)
def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    db: DbSession,
    settings: AppSettings,
    redis: Annotated[Redis, Depends(get_redis)],
):
    email = service.normalize_email(payload.email)
    # X-Forwarded-For só chega até aqui quando vem da rede do Nginx (--forwarded-allow-ips).
    ip = request.client.host if request.client else "desconhecido"
    try:
        register_attempt(redis, settings, email, ip)
    except TooManyAttemptsError as exc:
        logger.warning("login_bloqueado ip=%s", ip)
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            "Muitas tentativas. Aguarde e tente novamente.",
            headers={"Retry-After": str(exc.retry_after)},
        ) from exc

    admin = service.authenticate(db, email, payload.password.get_secret_value())
    if admin is None:
        logger.warning("login_falhou ip=%s", ip)
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "E-mail ou senha inválidos.")

    clear_attempts(redis, email, ip)
    previous_token = request.cookies.get(session_cookie(settings))
    if previous_token:
        service.close_session(db, previous_token)
    token = service.open_session(db, admin, settings)
    response.set_cookie(
        session_cookie(settings),
        token,
        max_age=settings.session_absolute_hours * 3600,
        httponly=True,
        secure=settings.cookie_secure,
        samesite="strict",
        path="/",
    )
    logger.info("login_ok ip=%s", ip)
    return admin


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(request: Request, response: Response, db: DbSession, settings: AppSettings) -> None:
    token = request.cookies.get(session_cookie(settings))
    if token:
        service.close_session(db, token)
    response.delete_cookie(
        session_cookie(settings),
        path="/",
        httponly=True,
        secure=settings.cookie_secure,
        samesite="strict",
    )


@router.get("/me", response_model=AdminOut)
def me(admin: CurrentAdmin):
    return admin
