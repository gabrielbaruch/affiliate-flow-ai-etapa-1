import logging
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from fastapi.responses import JSONResponse
from redis import Redis
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.redis import get_redis
from app.modules.auth import service, two_factor
from app.modules.auth.dependencies import AppSettings, CurrentAdmin, DbSession, session_cookie
from app.modules.auth.models import AdminUser
from app.modules.auth.rate_limit import (
    TooManyAttemptsError,
    clear_attempts,
    clear_codes,
    register_attempt,
    register_code_attempt,
    register_confirmation,
)
from app.modules.auth.schemas import (
    AdminOut,
    CodeRequest,
    FullConfirmation,
    LoginRequest,
    LoginStarted,
    PasswordConfirmation,
    RecoveryCodes,
    TwoFactorSetup,
    TwoFactorStatus,
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/auth", tags=["auth"])


RedisClient = Annotated[Redis, Depends(get_redis)]


def _challenge_cookie(settings: Settings) -> str:
    return "__Host-affiliate_login" if settings.cookie_secure else "affiliate_login"


def _cookie_options(settings: Settings) -> dict:
    return {"httponly": True, "secure": settings.cookie_secure, "samesite": "strict", "path": "/"}


def _client_ip(request: Request) -> str:
    # X-Forwarded-For só chega até aqui quando vem da rede do Nginx (--forwarded-allow-ips).
    return request.client.host if request.client else "desconhecido"


def _too_many(exc: TooManyAttemptsError) -> HTTPException:
    return HTTPException(
        status.HTTP_429_TOO_MANY_REQUESTS,
        "Muitas tentativas. Aguarde e tente novamente.",
        headers={"Retry-After": str(exc.retry_after)},
    )


def _enter(
    request: Request, response: Response, db: Session, settings: Settings, admin: AdminUser
) -> None:
    previous_token = request.cookies.get(session_cookie(settings))
    if previous_token:
        service.close_session(db, previous_token)
    token = service.open_session(db, admin, settings)
    response.set_cookie(
        session_cookie(settings),
        token,
        max_age=settings.session_absolute_hours * 3600,
        **_cookie_options(settings),
    )
    logger.info("login_ok ip=%s", _client_ip(request))


@router.post(
    "/login",
    response_model=AdminOut,
    responses={status.HTTP_202_ACCEPTED: {"model": LoginStarted}},
)
def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    db: DbSession,
    settings: AppSettings,
    redis: RedisClient,
):
    email = service.normalize_email(payload.email)
    ip = _client_ip(request)
    try:
        register_attempt(redis, settings, email, ip)
    except TooManyAttemptsError as exc:
        logger.warning("login_bloqueado ip=%s", ip)
        raise _too_many(exc) from exc

    admin = service.authenticate(db, email, payload.password.get_secret_value())
    if admin is None:
        logger.warning("login_falhou ip=%s", ip)
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "E-mail ou senha inválidos.")

    if admin.totp_enabled_at is not None:
        # O contador só zera no fim: a senha sozinha não pode render tentativas sem limite.
        db.commit()
        started = JSONResponse(LoginStarted().model_dump(), status.HTTP_202_ACCEPTED)
        started.set_cookie(
            _challenge_cookie(settings),
            two_factor.open_challenge(redis, admin),
            max_age=two_factor.CHALLENGE_SECONDS,
            **_cookie_options(settings),
        )
        return started

    clear_attempts(redis, email, ip)
    _enter(request, response, db, settings, admin)
    return admin


@router.post("/login/code", response_model=AdminOut)
def login_code(
    payload: CodeRequest,
    request: Request,
    response: Response,
    db: DbSession,
    settings: AppSettings,
    redis: RedisClient,
):
    """Segunda etapa: o código do aplicativo ou um de recuperação."""
    ip = _client_ip(request)
    token = request.cookies.get(_challenge_cookie(settings), "")
    try:
        challenge, admin = two_factor.take_attempt(redis, db, token)
        register_code_attempt(redis, settings, admin.id)
        if not two_factor.check_code(db, admin, payload.code):
            db.rollback()
            logger.warning("codigo_falhou ip=%s", ip)
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, two_factor.WRONG_CODE)
        two_factor.close_challenge(redis, challenge)
    except two_factor.ChallengeGoneError as exc:
        db.rollback()
        raise HTTPException(
            status.HTTP_410_GONE, "Tempo ou tentativas esgotados. Digite a senha de novo."
        ) from exc
    except TooManyAttemptsError as exc:
        logger.warning("codigo_bloqueado ip=%s", ip)
        raise _too_many(exc) from exc
    clear_attempts(redis, admin.email, ip)
    clear_codes(redis, admin.id)
    # Grava o uso do código junto com a sessão.
    _enter(request, response, db, settings, admin)
    response.delete_cookie(_challenge_cookie(settings), **_cookie_options(settings))
    return admin


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(request: Request, response: Response, db: DbSession, settings: AppSettings) -> None:
    token = request.cookies.get(session_cookie(settings))
    if token:
        service.close_session(db, token)
    response.delete_cookie(session_cookie(settings), **_cookie_options(settings))


@router.get("/me", response_model=AdminOut)
def me(admin: CurrentAdmin):
    return admin


# --- verificação em duas etapas, dentro do painel ---


@contextmanager
def _confirming(redis: Redis, settings: Settings, admin: AdminUser) -> Iterator[None]:
    """Limita as tentativas de senha e código de quem já está com a sessão aberta."""
    try:
        register_confirmation(redis, settings, admin.id)
    except TooManyAttemptsError as exc:
        raise _too_many(exc) from exc
    admin_id = admin.id
    yield
    clear_codes(redis, admin_id)


@router.get("/two-factor", response_model=TwoFactorStatus)
def two_factor_status(db: DbSession, admin: CurrentAdmin):
    return two_factor.status(db, admin)


@router.post("/two-factor/setup", response_model=TwoFactorSetup)
def two_factor_setup(
    payload: PasswordConfirmation,
    db: DbSession,
    admin: CurrentAdmin,
    settings: AppSettings,
    redis: RedisClient,
):
    with _confirming(redis, settings, admin):
        return two_factor.set_up(db, admin, payload.password.get_secret_value())


@router.post("/two-factor/enable", response_model=RecoveryCodes)
def two_factor_enable(
    payload: CodeRequest,
    request: Request,
    db: DbSession,
    admin: CurrentAdmin,
    settings: AppSettings,
    redis: RedisClient,
):
    session_hash = service.hash_token(request.cookies[session_cookie(settings)])
    with _confirming(redis, settings, admin):
        return {"codes": two_factor.enable(db, admin, payload.code, session_hash)}


@router.post("/two-factor/recovery-codes", response_model=RecoveryCodes)
def two_factor_recovery_codes(
    payload: FullConfirmation,
    db: DbSession,
    admin: CurrentAdmin,
    settings: AppSettings,
    redis: RedisClient,
):
    password = payload.password.get_secret_value()
    with _confirming(redis, settings, admin):
        return {"codes": two_factor.renew_recovery_codes(db, admin, password, payload.code)}


@router.post("/two-factor/disable", status_code=status.HTTP_204_NO_CONTENT)
def two_factor_disable(
    payload: FullConfirmation,
    db: DbSession,
    admin: CurrentAdmin,
    settings: AppSettings,
    redis: RedisClient,
) -> None:
    with _confirming(redis, settings, admin):
        two_factor.disable(db, admin, payload.password.get_secret_value(), payload.code)
