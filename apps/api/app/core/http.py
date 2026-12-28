"""Proteções HTTP aplicadas a toda a API."""

import logging
import re
from collections.abc import Callable

from fastapi import FastAPI, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from redis.exceptions import RedisError
from sqlalchemy.exc import OperationalError
from starlette.middleware.trustedhost import TrustedHostMiddleware
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.core.config import Settings
from app.core.errors import ConflictError, FieldError, NotFoundError, ProviderError

logger = logging.getLogger(__name__)

SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}
MAX_BODY_BYTES = 1024 * 1024
# Só o envio de mídia aceita mais: 50 MB de arquivo e folga para os campos do formulário.
UPLOAD_PATH = "/api/v1/media"
MAX_UPLOAD_BYTES = 51 * 1024 * 1024
PROOF_PATH = re.compile(rf"{UPLOAD_PATH}/[0-9a-f-]{{36}}/license-proofs")
MAX_PROOF_BODY_BYTES = 6 * 1024 * 1024
VIDEO_PART_PATH = re.compile(r"/api/v1/uploads/[0-9a-f-]{36}/parts")
MAX_VIDEO_PART_BYTES = 8 * 1024 * 1024
CSV_PATHS = {
    f"/api/v1{path}{step}"
    for path in ("/analytics/imports", "/imports")
    for step in ("", "/preview")
}
# 1 MB de arquivo e folga para os campos do formulário.
MAX_CSV_BODY_BYTES = MAX_BODY_BYTES + 64 * 1024
TOO_LARGE = "Envio grande demais."
MESSAGES = {
    "missing": "Campo obrigatório.",
    "string_too_short": "Texto curto demais.",
    "string_too_long": "Texto longo demais.",
    "greater_than": "O valor precisa ser maior que {gt}.",
    "greater_than_equal": "O valor mínimo é {ge}.",
    "less_than_equal": "O valor máximo é {le}.",
    "decimal_max_places": "Use no máximo {decimal_places} casas decimais.",
    "decimal_parsing": "Informe um número válido.",
    "decimal_type": "Informe um número válido.",
    "literal_error": "Valor não aceito.",
    "enum": "Valor não aceito.",
    "date_from_datetime_parsing": "Informe uma data válida.",
    "date_parsing": "Informe uma data válida.",
    "too_long": "O máximo é de {max_length} {unit}.",
    "too_short": "O mínimo é de {min_length} {unit}.",
    "extra_forbidden": "Campo não aceito.",
    "less_than": "O valor precisa ser menor que {lt}.",
    "float_parsing": "Informe um número válido.",
    "int_parsing": "Informe um número inteiro.",
    "uuid_parsing": "Identificador inválido.",
}
SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Cache-Control": "no-store",
}


class _HideLoginCodes(logging.Filter):
    """O retorno do login de uma rede traz códigos no endereço; o log guarda só o caminho."""

    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.args, tuple):
            record.args = tuple(
                arg.split("?", 1)[0] if isinstance(arg, str) and "/callback?" in arg else arg
                for arg in record.args
            )
        return True


def hide_login_codes() -> None:
    logging.getLogger("uvicorn.access").addFilter(_HideLoginCodes())


def _path_limit(path: str) -> int:
    if path == UPLOAD_PATH:
        return MAX_UPLOAD_BYTES
    if PROOF_PATH.fullmatch(path):
        return MAX_PROOF_BODY_BYTES
    if VIDEO_PART_PATH.fullmatch(path):
        return MAX_VIDEO_PART_BYTES
    if path in CSV_PATHS:
        return MAX_CSV_BODY_BYTES
    return MAX_BODY_BYTES


class BodyLimitMiddleware:
    """Conta os bytes recebidos. O Content-Length sozinho não basta: em envios `chunked`
    ele não existe, e o corpo é lido antes de a rota conferir o login."""

    def __init__(self, app: ASGIApp, is_authenticated: Callable[[Request], bool]) -> None:
        self.app = app
        self.is_authenticated = is_authenticated

    async def _limit(self, request: Request) -> int:
        limit = _path_limit(request.url.path)
        # Só quem está com sessão válida pode ocupar disco com arquivos maiores.
        if limit > MAX_BODY_BYTES:
            try:
                allowed = await run_in_threadpool(self.is_authenticated, request)
            except (OperationalError, RedisError):
                allowed = False  # A própria rota responde 503.
            if not allowed:
                return MAX_BODY_BYTES
        return limit

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or scope["method"] in SAFE_METHODS:
            return await self.app(scope, receive, send)
        request = Request(scope)
        limit = await self._limit(request)
        declared = request.headers.get("content-length", "0")
        if not declared.isdecimal() or int(declared) > limit:
            response = JSONResponse({"detail": TOO_LARGE}, status_code=413)
            return await response(scope, receive, send)
        received = 0

        async def counted() -> Message:
            nonlocal received
            message = await receive()
            received += len(message.get("body", b""))
            if received > limit:
                raise HTTPException(413, TOO_LARGE)
            return message

        await self.app(scope, counted, send)


def _translate(error: dict) -> str:
    template = MESSAGES.get(error["type"])
    if template:
        ctx = error.get("ctx", {})
        # O mesmo erro vale para textos ("Value") e para listas.
        unit = "caracteres" if ctx.get("field_type") == "Value" else "itens"
        return template.format(**ctx, unit=unit)
    return error["msg"].removeprefix("Value error, ")


def install_http_protections(
    app: FastAPI, settings: Settings, is_authenticated: Callable[[Request], bool]
) -> None:
    allowed_origins = set(settings.origin_list)
    app.add_middleware(BodyLimitMiddleware, is_authenticated=is_authenticated)

    @app.middleware("http")
    async def origin_check_and_headers(request: Request, call_next):
        # Defesa contra CSRF: navegadores sempre enviam Origin em métodos que alteram estado.
        if (
            request.method not in SAFE_METHODS
            and request.headers.get("origin") not in allowed_origins
        ):
            response = JSONResponse({"detail": "Origem não permitida."}, status_code=403)
        else:
            response = await call_next(request)
        for name, value in SECURITY_HEADERS.items():
            response.headers.setdefault(name, value)
        return response

    app.add_middleware(TrustedHostMiddleware, allowed_hosts=settings.host_list)

    @app.exception_handler(RequestValidationError)
    async def validation_error(_: Request, exc: RequestValidationError) -> JSONResponse:
        # A resposta padrão do FastAPI devolve o valor recebido, o que ecoaria senhas.
        errors = [{"loc": e["loc"], "msg": _translate(e), "type": e["type"]} for e in exc.errors()]
        return JSONResponse({"detail": errors}, status_code=422)

    @app.exception_handler(FieldError)
    async def field_error(_: Request, exc: FieldError) -> JSONResponse:
        error = {"loc": ["body", exc.field], "msg": str(exc), "type": "value_error"}
        return JSONResponse({"detail": [error]}, status_code=422)

    @app.exception_handler(NotFoundError)
    async def not_found(_: Request, exc: NotFoundError) -> JSONResponse:
        return JSONResponse({"detail": str(exc)}, status_code=404)

    @app.exception_handler(ConflictError)
    async def conflict(_: Request, exc: ConflictError) -> JSONResponse:
        return JSONResponse({"detail": str(exc)}, status_code=409)

    @app.exception_handler(ProviderError)
    async def provider_error(_: Request, exc: ProviderError) -> JSONResponse:
        return JSONResponse({"detail": str(exc)}, status_code=502)

    async def dependency_unavailable(_: Request, exc: Exception) -> JSONResponse:
        logger.error("dependencia_indisponivel tipo=%s", type(exc).__name__)
        return JSONResponse({"detail": "Serviço temporariamente indisponível."}, status_code=503)

    app.add_exception_handler(OperationalError, dependency_unavailable)
    app.add_exception_handler(RedisError, dependency_unavailable)
