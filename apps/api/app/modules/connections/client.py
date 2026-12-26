"""Chamadas às plataformas, sempre pela porta de saída quando ela existe (app/gateway.py).

Nunca registra endereço, parâmetros nem resposta: todos podem conter segredos.
"""

import http.client
import json
import logging
import urllib.error
import urllib.parse
import urllib.request
from typing import BinaryIO

from app.core.config import get_settings

logger = logging.getLogger(__name__)
TIMEOUT_SECONDS = 20
UPLOAD_TIMEOUT_SECONDS = 120
MAX_RESPONSE_BYTES = 1024 * 1024


class PlatformError(Exception):
    """Falha ao falar com a plataforma. A mensagem pode ser mostrada na tela."""


class RefusedError(PlatformError):
    """A plataforma respondeu que não: o pedido com certeza não foi feito."""


class AccessInvalidError(RefusedError):
    """A plataforma não aceita mais este acesso: é preciso conectar de novo."""


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def request(
    method: str,
    url: str,
    *,
    query: dict[str, str] | None = None,
    form: dict[str, str] | None = None,
    json_body: dict | None = None,
    bearer: str | None = None,
) -> tuple[int, dict]:
    """Devolve a situação HTTP e o JSON, também quando a plataforma recusa."""
    if query:
        url = f"{url}?{urllib.parse.urlencode(query)}"
    data = urllib.parse.urlencode(form).encode() if form is not None else None
    headers = {"Authorization": f"Bearer {bearer}"} if bearer else {}
    if json_body is not None:
        data = json.dumps(json_body).encode()
        headers["Content-Type"] = "application/json; charset=UTF-8"
    status, body = _send(method, url, data, headers, TIMEOUT_SECONDS)
    try:
        parsed = json.loads(body) if body.strip() else {}
    except ValueError as exc:
        logger.warning("plataforma_resposta_invalida")
        raise PlatformError("A plataforma respondeu de um jeito inesperado.") from exc
    return status, parsed if isinstance(parsed, dict) else {"value": parsed}


def upload(method: str, url: str, content: BinaryIO, headers: dict[str, str]) -> tuple[int, dict]:
    """Envia um arquivo aos poucos, sem carregá-lo na memória. A resposta pode não ser JSON."""
    status, body = _send(method, url, content, headers, UPLOAD_TIMEOUT_SECONDS)
    try:
        parsed = json.loads(body)
    except ValueError:
        parsed = {}
    return status, parsed if isinstance(parsed, dict) else {}


def _send(
    method: str, url: str, data: bytes | BinaryIO | None, headers: dict[str, str], timeout: float
) -> tuple[int, bytes]:
    # Os endereços são constantes dos adaptadores ou conferidos por eles.
    call = urllib.request.Request(url, data, headers, method=method)  # noqa: S310
    proxy = get_settings().egress_proxy
    opener = urllib.request.build_opener(
        urllib.request.ProxyHandler({"https": proxy} if proxy else {}), _NoRedirect
    )
    try:
        try:
            response = opener.open(call, timeout=timeout)
        except urllib.error.HTTPError as exc:
            response = exc
        with response:
            status, body = response.status, response.read(MAX_RESPONSE_BYTES + 1)
        if len(body) > MAX_RESPONSE_BYTES:
            logger.warning("plataforma_resposta_invalida")
            raise PlatformError("A plataforma respondeu de um jeito inesperado.")
    except (OSError, http.client.HTTPException) as exc:
        logger.warning("plataforma_sem_conexao tipo=%s", type(exc).__name__)
        raise PlatformError("Sem conexão com a plataforma. Tente de novo em instantes.") from exc
    if status >= 500:
        raise PlatformError("A plataforma está com problemas. Tente de novo em instantes.")
    return status, body
