"""TikTok pelo Login Kit de programa instalado, que aceita voltar para localhost.

Fontes e o que ainda falta confirmar com conta real: docs/etapa-9d-conexoes.md.
"""

import hashlib
import urllib.parse
from datetime import UTC, datetime, timedelta

from app.core.config import get_settings
from app.modules.connections import client
from app.modules.connections.base import Account, Tokens, safe_code
from app.modules.connections.client import AccessInvalidError, RefusedError

API = "https://open.tiktokapis.com"
AUTHORIZE = "https://www.tiktok.com/v2/auth/authorize/"
INVALID_TOKEN = {"access_token_invalid", "invalid_grant"}


DIRECT_SCOPE = "video.publish"
MESSAGES = {
    "scope_not_authorized": "Falta permissão. Desconecte e conecte a conta de novo.",
    "rate_limit_exceeded": "Pedidos demais em pouco tempo. Espere um minuto.",
    "spam_risk_too_many_pending_share": "Já há rascunhos demais esperando no aplicativo do TikTok."
    " Conclua ou apague algum e tente em até 24 horas.",
    "spam_risk_too_many_posts": "A conta chegou ao limite de publicações por API em 24 horas.",
    "reached_active_user_cap": "O aplicativo chegou ao limite diário de contas da TikTok.",
    "unaudited_client_can_only_post_to_private_accounts": "Sem a auditoria da TikTok, só é"
    " possível publicar direto em conta privada.",
}


def check_reply(status: int, code: object) -> None:
    if status == 200 and code in (None, "", "ok"):
        return
    message = f"A TikTok recusou o pedido (código {safe_code(code)}). {MESSAGES.get(code, '')}"
    raise (AccessInvalidError if code in INVALID_TOKEN else RefusedError)(message.strip())


def _after(seconds: object) -> datetime | None:
    # O prazo é o que a TikTok devolve: as páginas dela publicam números diferentes.
    return datetime.now(UTC) + timedelta(seconds=int(seconds)) if seconds else None


class TikTok:
    key = "tiktok"
    label = "TikTok"

    @property
    def scopes(self) -> dict[str, str]:
        scopes = {
            "user.info.basic": "Identificar a conta",
            "video.upload": "Enviar vídeo como rascunho, quando você autorizar",
        }
        # A TikTok só concede esta depois de aprovar o aplicativo. Pedir antes derruba o login.
        if get_settings().tiktok_direct_post:
            scopes[DIRECT_SCOPE] = "Publicar direto na conta, quando você autorizar"
        return scopes

    def missing_settings(self) -> list[str]:
        settings = get_settings()
        found = {
            "TIKTOK_CLIENT_KEY": settings.tiktok_client_key,
            "TIKTOK_CLIENT_SECRET": settings.tiktok_client_secret.get_secret_value(),
        }
        return [name for name, value in found.items() if not value]

    def authorize_url(
        self, *, state: str, verifier: str, redirect_uri: str, portfolio: bool
    ) -> str:
        params = {
            "client_key": get_settings().tiktok_client_key,
            "response_type": "code",
            "scope": ",".join(self.scopes),
            "redirect_uri": redirect_uri,
            "state": state,
            # A TikTok pede o resumo em hexadecimal, diferente do padrão PKCE.
            "code_challenge": hashlib.sha256(verifier.encode()).hexdigest(),
            "code_challenge_method": "S256",
        }
        return f"{AUTHORIZE}?{urllib.parse.urlencode(params)}"

    def _post(self, path: str, form: dict[str, str]) -> dict:
        settings = get_settings()
        app = {
            "client_key": settings.tiktok_client_key,
            "client_secret": settings.tiktok_client_secret.get_secret_value(),
        }
        status, data = client.request("POST", f"{API}{path}", form=app | form)
        check_reply(status, data.get("error"))
        return data

    def _tokens(self, data: dict) -> Tokens:
        return Tokens(
            access=data["access_token"],
            access_expires_at=_after(data.get("expires_in")),
            refresh=data["refresh_token"],
            expires_at=_after(data.get("refresh_expires_in")),
            scopes=tuple(sorted(filter(None, data.get("scope", "").split(",")))),
        )

    def _name(self, access: str) -> str:
        status, data = client.request(
            "GET",
            f"{API}/v2/user/info/",
            query={"fields": "open_id,display_name"},
            bearer=access,
        )
        check_reply(status, (data.get("error") or {}).get("code"))
        return data.get("data", {}).get("user", {}).get("display_name") or "Conta do TikTok"

    def connect(self, *, code: str, verifier: str, redirect_uri: str) -> list[Account]:
        data = self._post(
            "/v2/oauth/token/",
            {
                "grant_type": "authorization_code",
                "code": code,
                "code_verifier": verifier,
                "redirect_uri": redirect_uri,
            },
        )
        tokens = self._tokens(data)
        return [Account(data["open_id"], self._name(tokens.access), data["open_id"], tokens)]

    def inspect(self, external_id: str, tokens: Tokens) -> tuple[str, Tokens]:
        return self._name(tokens.access), tokens

    def renew(self, tokens: Tokens) -> Tokens:
        if tokens.refresh is None:
            raise AccessInvalidError("A TikTok pede um novo login.")
        form = {"grant_type": "refresh_token", "refresh_token": tokens.refresh}
        return self._tokens(self._post("/v2/oauth/token/", form))

    def revoke(self, grantor_id: str, tokens: Tokens) -> None:
        self._post("/v2/oauth/revoke/", {"token": tokens.access})
