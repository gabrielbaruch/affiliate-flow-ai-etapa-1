"""Proteções HTTP aplicadas a toda a API."""

import logging
import re

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from redis.exceptions import RedisError
from sqlalchemy.exc import OperationalError
from starlette.middleware.trustedhost import TrustedHostMiddleware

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
CSV_PATHS = {"/api/v1/analytics/imports", "/api/v1/analytics/imports/preview"}
# 1 MB de arquivo e folga para os campos do formulário.
MAX_CSV_BODY_BYTES = MAX_BODY_BYTES + 64 * 1024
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
    "too_long": "O máximo é de {max_length} itens.",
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


def _body_limit(request: Request) -> int:
    # Exige ao menos um cookie, para que um visitante sem login não ocupe disco com envios.
    if request.cookies:
        if request.url.path == UPLOAD_PATH:
            return MAX_UPLOAD_BYTES
        if PROOF_PATH.fullmatch(request.url.path):
            return MAX_PROOF_BODY_BYTES
        if request.url.path in CSV_PATHS:
            return MAX_CSV_BODY_BYTES
    return MAX_BODY_BYTES


def _translate(error: dict) -> str:
    template = MESSAGES.get(error["type"])
    if template:
        return template.format(**error.get("ctx", {}))
    return error["msg"].removeprefix("Value error, ")


def install_http_protections(app: FastAPI, settings: Settings) -> None:
    allowed_origins = set(settings.origin_list)

    @app.middleware("http")
    async def origin_check_and_headers(request: Request, call_next):
        # Defesa contra CSRF: navegadores sempre enviam Origin em métodos que alteram estado.
        if (
            request.method not in SAFE_METHODS
            and request.headers.get("origin") not in allowed_origins
        ):
            response = JSONResponse({"detail": "Origem não permitida."}, status_code=403)
        elif int(request.headers.get("content-length") or 0) > _body_limit(request):
            response = JSONResponse({"detail": "Envio grande demais."}, status_code=413)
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
