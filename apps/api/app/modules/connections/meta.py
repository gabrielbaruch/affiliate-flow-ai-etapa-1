"""Instagram pelo login do Facebook, o único caminho que aceita vídeo enviado deste computador.

Guarda só o acesso da Página ligada à conta, não o da pessoa. Fontes e o que ainda falta
confirmar com conta real: docs/etapa-9d-conexoes.md.
"""

import hashlib
import hmac
import urllib.parse
from datetime import UTC, datetime

from app.core.config import get_settings
from app.modules.connections import client
from app.modules.connections.base import Account, Tokens, safe_code
from app.modules.connections.client import AccessInvalidError, PlatformError, RefusedError

VERSION = "v27.0"
GRAPH = f"https://graph.facebook.com/{VERSION}"
DIALOG = f"https://www.facebook.com/{VERSION}/dialog/oauth"
INVALID_TOKEN = 190
PORTFOLIO_SCOPE = "business_management"


def _moment(seconds: object) -> datetime | None:
    """A Meta usa 0 para "sem prazo"."""
    return datetime.fromtimestamp(int(seconds), UTC) if seconds else None


def call(method: str, path: str, params: dict[str, str]) -> dict:
    # A legenda não cabe com folga em um endereço, por isso o POST vai no corpo.
    place = "form" if method == "POST" else "query"
    status, data = client.request(method, f"{GRAPH}{path}", **{place: params})
    if status == 200 and "error" not in data:
        return data
    error = data.get("error")
    code = error.get("code") if isinstance(error, dict) else None
    message = f"A Meta recusou o pedido (código {safe_code(code)})."
    raise (AccessInvalidError if code == INVALID_TOKEN else RefusedError)(message)


class Instagram:
    key = "instagram"
    label = "Instagram"
    scopes = {
        "instagram_basic": "Identificar a conta",
        "instagram_content_publish": "Publicar na conta, quando você autorizar",
        "pages_show_list": "Encontrar a Página do Facebook ligada à conta",
        "pages_read_engagement": "Ler os dados dessa Página",
    }

    def missing_settings(self) -> list[str]:
        settings = get_settings()
        found = {
            "META_APP_ID": settings.meta_app_id,
            "META_APP_SECRET": settings.meta_app_secret.get_secret_value(),
        }
        return [name for name, value in found.items() if not value]

    def signed(self, token: str) -> dict[str, str]:
        """A prova mostra que o pedido vem de quem tem a chave do aplicativo."""
        secret = get_settings().meta_app_secret.get_secret_value().encode()
        proof = hmac.new(secret, token.encode(), hashlib.sha256).hexdigest()
        return {"access_token": token, "appsecret_proof": proof}

    def _app_token(self) -> str:
        settings = get_settings()
        return f"{settings.meta_app_id}|{settings.meta_app_secret.get_secret_value()}"

    def authorize_url(
        self, *, state: str, verifier: str, redirect_uri: str, portfolio: bool
    ) -> str:
        settings = get_settings()
        params = {
            "client_id": settings.meta_app_id,
            "redirect_uri": redirect_uri,
            "state": state,
            "response_type": "code",
        }
        if settings.meta_login_config_id:
            # No "Login do Facebook para Empresas", as permissões ficam na configuração.
            params["config_id"] = settings.meta_login_config_id
        else:
            params["scope"] = ",".join([*self.scopes, *([PORTFOLIO_SCOPE] if portfolio else [])])
        return f"{DIALOG}?{urllib.parse.urlencode(params)}"

    def connect(self, *, code: str, verifier: str, redirect_uri: str) -> list[Account]:
        settings = get_settings()
        app = {
            "client_id": settings.meta_app_id,
            "client_secret": settings.meta_app_secret.get_secret_value(),
        }
        short = call(
            "GET", "/oauth/access_token", app | {"redirect_uri": redirect_uri, "code": code}
        )
        # Só o acesso longo da pessoa gera um acesso de Página sem prazo curto.
        long = call(
            "GET",
            "/oauth/access_token",
            app | {"grant_type": "fb_exchange_token", "fb_exchange_token": short["access_token"]},
        )
        proof = self.signed(long["access_token"])
        person = call("GET", "/me", proof | {"fields": "id"})
        pages = call(
            "GET",
            "/me/accounts",
            proof
            | {"fields": "access_token,instagram_business_account{id,username}", "limit": "100"},
        )
        accounts = []
        for page in pages.get("data", []):
            profile, token = page.get("instagram_business_account"), page.get("access_token")
            if not profile or not token:
                continue
            tokens = self._read(token)
            name = f"@{profile['username']}" if profile.get("username") else profile["id"]
            accounts.append(Account(profile["id"], name, person["id"], tokens))
        if not accounts:
            raise PlatformError(
                "Nenhuma conta profissional do Instagram ligada a uma Página do Facebook foi"
                " encontrada. Confira a ligação e escolha a Página durante o login. Se a Página"
                " estiver em um portfólio empresarial, marque essa opção e tente de novo."
            )
        return accounts

    def _read(self, token: str) -> Tokens:
        try:
            data = call(
                "GET", "/debug_token", {"input_token": token, "access_token": self._app_token()}
            )["data"]
        except AccessInvalidError as exc:
            # Aqui a recusa é da chave do aplicativo, não do acesso da conta.
            raise PlatformError("A Meta recusou a chave do aplicativo.") from exc
        if not data.get("is_valid"):
            raise AccessInvalidError("A Meta não aceita mais este acesso.")
        limits = [data.get("expires_at"), data.get("data_access_expires_at")]
        return Tokens(
            access=token,
            access_expires_at=_moment(data.get("expires_at")),
            expires_at=min(filter(None, map(_moment, limits)), default=None),
            scopes=tuple(sorted(data.get("scopes", []))),
        )

    def inspect(self, external_id: str, tokens: Tokens) -> tuple[str, Tokens]:
        current = self._read(tokens.access)
        profile = call(
            "GET", f"/{external_id}", self.signed(tokens.access) | {"fields": "username"}
        )
        return f"@{profile['username']}" if profile.get("username") else external_id, current

    def renew(self, tokens: Tokens) -> Tokens:
        raise AccessInvalidError("O Instagram pede um novo login.")

    def revoke(self, grantor_id: str, tokens: Tokens) -> None:
        call("DELETE", f"/{grantor_id}/permissions", {"access_token": self._app_token()})
