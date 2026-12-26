"""Chamadas às plataformas, sempre pela porta de saída quando ela existe (app/gateway.py).

Nunca registra endereço, parâmetros nem resposta: todos podem conter segredos.
"""

import json
import logging
import urllib.error
import urllib.parse
import urllib.request

from app.core.config import get_settings

logger = logging.getLogger(__name__)
TIMEOUT_SECONDS = 20
MAX_RESPONSE_BYTES = 1024 * 1024


class PlatformError(Exception):
    """Falha ao falar com a plataforma. A mensagem pode ser mostrada na tela."""


class AccessInvalidError(PlatformError):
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
    bearer: str | None = None,
) -> tuple[int, dict]:
    """Devolve a situação HTTP e o JSON, também quando a plataforma recusa."""
    if query:
        url = f"{url}?{urllib.parse.urlencode(query)}"
    data = urllib.parse.urlencode(form).encode() if form is not None else None
    headers = {"Authorization": f"Bearer {bearer}"} if bearer else {}
    # Os endereços são constantes dos adaptadores, nunca informados pelo usuário.
    call = urllib.request.Request(url, data, headers, method=method)  # noqa: S310
    proxy = get_settings().egress_proxy
    opener = urllib.request.build_opener(
        urllib.request.ProxyHandler({"https": proxy} if proxy else {}), _NoRedirect
    )
    try:
        try:
            response = opener.open(call, timeout=TIMEOUT_SECONDS)
        except urllib.error.HTTPError as exc:
            response = exc
        with response:
            status, body = response.status, response.read(MAX_RESPONSE_BYTES + 1)
        if len(body) > MAX_RESPONSE_BYTES:
            raise ValueError
        parsed = json.loads(body) if body.strip() else {}
    except ValueError as exc:
        logger.warning("plataforma_resposta_invalida")
        raise PlatformError("A plataforma respondeu de um jeito inesperado.") from exc
    except OSError as exc:
        logger.warning("plataforma_sem_conexao tipo=%s", type(exc).__name__)
        raise PlatformError("Sem conexão com a plataforma. Tente de novo em instantes.") from exc
    if status >= 500:
        raise PlatformError("A plataforma está com problemas. Tente de novo em instantes.")
    return status, parsed if isinstance(parsed, dict) else {"value": parsed}
