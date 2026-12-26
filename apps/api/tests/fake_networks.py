"""Meta e TikTok de mentira, em um servidor HTTP local. Não provam a conexão real."""

import hashlib
import hmac
import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qsl, urlsplit

META_SECRET = "segredo-meta-de-teste"
TIKTOK_SECRET = "segredo-tiktok-de-teste"
META_SCOPES = [
    "instagram_basic", "instagram_content_publish", "pages_show_list", "pages_read_engagement",
]  # fmt: skip


class FakeNetworks:
    """O estado das plataformas; os testes mudam os campos para provocar cada situação."""

    def __init__(self) -> None:
        self.requests: list[tuple[str, str, dict]] = []
        self.challenge = ""
        self.redirect_uri = ""
        self.failure: tuple[int, bytes] | None = None
        self.delay = 0.0
        self.meta_scopes = list(META_SCOPES)
        self.pages = [("17841", "loja_teste")]
        self.page_valid = True
        self.page_expires = 0
        self.data_expires = int(time.time()) + 90 * 86400
        self.tiktok_scopes = "user.info.basic,video.upload"
        self.generation = 1
        self.access_valid = True
        self.refresh_valid = True
        self.expires_in = 86400
        self.revoked: list[str] = []
        # Publicação: o que a rede recebeu e como responde.
        self.received: dict[str, bytes] = {}
        self.fail_on: dict[str, tuple[int, bytes]] = {}
        self.fail_after: set[str] = set()
        self.container_status = "FINISHED"
        self.quota = (0, 100)
        self.published: list[str] = []
        self.drafts: list[dict] = []
        self.tiktok_status: dict = {"status": "SEND_TO_USER_INBOX"}
        self.privacy = ["PUBLIC_TO_EVERYONE", "MUTUAL_FOLLOW_FRIENDS", "SELF_ONLY"]
        self.ranges: list[str] = []
        self.on_upload = lambda: None
        fake = self

        class Handler(BaseHTTPRequestHandler):
            def _answer(self) -> None:
                size = int(self.headers.get("Content-Length") or 0)
                parts = urlsplit(self.path)
                raw_body = self.rfile.read(size)
                fields = dict(parse_qsl(parts.query))
                kind = self.headers.get("Content-Type") or ""
                if "json" in kind:
                    fields |= json.loads(raw_body)
                elif parts.path.startswith(("/rupload/", "/envio/")):
                    fields |= {"arquivo": raw_body, "cabecalhos": dict(self.headers)}
                else:
                    fields |= dict(parse_qsl(raw_body.decode()))
                fields["bearer"] = (self.headers.get("Authorization") or "").removeprefix("Bearer ")
                fake.requests.append((self.command, parts.path, fields))
                time.sleep(fake.delay)
                broken = next((fake.fail_on[k] for k in fake.fail_on if k in parts.path), None)
                after = any(k in parts.path for k in fake.fail_after)
                if fake.failure or (broken and not after):
                    status, body = fake.failure or broken
                else:
                    status, body = fake.route(self.command, parts.path, fields)
                    # O pedido deu certo lá, mas a resposta se perde no caminho.
                    status, body = broken if after and broken else (status, body)
                raw = body if isinstance(body, bytes) else json.dumps(body).encode()
                self.send_response(status)
                self.send_header("Content-Length", str(len(raw)))
                if status == 302:
                    self.send_header("Location", "/roubado")
                self.end_headers()
                self.wfile.write(raw)

            do_GET = do_POST = do_PUT = do_DELETE = _answer

            def log_message(self, *args) -> None:
                pass

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_port}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def close(self) -> None:
        self.server.shutdown()
        self.server.server_close()

    def paths(self) -> list[str]:
        return [f"{method} {path}" for method, path, _ in self.requests]

    def route(self, method: str, path: str, data: dict) -> tuple[int, object]:
        if path.startswith("/graph"):
            return self.meta(method, path.removeprefix("/graph"), data)
        if path.startswith("/rupload/"):
            assert data["cabecalhos"]["Authorization"].startswith("OAuth pagina-")
            assert int(data["cabecalhos"]["File_Size"]) == len(data["arquivo"])
            self.received[path.rsplit("/", 1)[-1]] = data["arquivo"]
            self.on_upload()
            return 200, {"success": True}
        if path.startswith("/envio/"):
            assert "Authorization" not in data["cabecalhos"]
            self.ranges.append(data["cabecalhos"]["Content-Range"])
            key = path.rsplit("/", 1)[-1]
            self.received[key] = self.received.get(key, b"") + data["arquivo"]
            self.on_upload()
            return 201, b""
        return self.tiktok(path, data)

    # --- Meta ---

    def meta(self, method: str, path: str, data: dict) -> tuple[int, object]:
        def error(code: int) -> tuple[int, object]:
            return 400, {"error": {"message": "texto da plataforma", "code": code}}

        app_token = f"1234|{META_SECRET}"
        if path == "/oauth/access_token":
            if data.get("client_secret") != META_SECRET:
                return error(1)
            if data.get("grant_type") == "fb_exchange_token":
                assert data["fb_exchange_token"] == "pessoa-curto"
                return 200, {"access_token": "pessoa-longo", "token_type": "bearer"}
            if data.get("code") != "codigo-bom" or data["redirect_uri"] != self.redirect_uri:
                return error(100)
            return 200, {"access_token": "pessoa-curto", "expires_in": 3600}
        if path == "/debug_token":
            if data["access_token"] != app_token:
                return error(190)
            return 200, {
                "data": {
                    "is_valid": self.page_valid,
                    "expires_at": self.page_expires,
                    "data_access_expires_at": self.data_expires,
                    "scopes": self.meta_scopes,
                }
            }
        if method == "DELETE":
            assert (path, data["access_token"]) == ("/900/permissions", app_token)
            self.revoked.append("meta")
            return 200, {"success": True}
        token = data["access_token"]
        proof = hmac.new(META_SECRET.encode(), token.encode(), hashlib.sha256).hexdigest()
        assert data["appsecret_proof"] == proof
        if path == "/me":
            return 200, {"id": "900"}
        if path == "/me/accounts":
            pages = [{"id": "1", "access_token": "pagina-sem-instagram"}]
            for external_id, name in self.pages:
                account = {"id": external_id, "username": name}
                pages.append(
                    {"access_token": f"pagina-{name}", "instagram_business_account": account}
                )
            return 200, {"data": pages}
        if path.endswith("/content_publishing_limit"):
            used, total = self.quota
            return 200, {"data": [{"quota_usage": used, "config": {"quota_total": total}}]}
        if path.endswith("/media"):
            self.drafts.append(data)
            return 200, {"id": f"item{len(self.drafts)}"}
        if path.endswith("/media_publish"):
            self.published.append(data["creation_id"])
            self.container_status = "PUBLISHED"
            return 200, {"id": "media1"}
        if path == "/media1":
            return 200, {"permalink": "https://www.instagram.com/reel/abc/"}
        if path.startswith("/item"):
            return 200, {"status_code": self.container_status, "status": "x 2207026 y"}
        name = dict(self.pages)[path.strip("/")]
        return 200, {"username": name, "id": path.strip("/")}

    # --- TikTok ---

    def tiktok(self, path: str, data: dict) -> tuple[int, object]:
        if path == "/v2/user/info/":
            if data["bearer"] != f"acesso-{self.generation}" or not self.access_valid:
                return 401, {"error": {"code": "access_token_invalid", "message": "x"}}
            return 200, {
                "data": {"user": {"open_id": "abc", "display_name": "Loja Teste"}},
                "error": {"code": "ok", "message": ""},
            }
        if path.startswith("/v2/post/publish/"):
            assert data["bearer"] == f"acesso-{self.generation}"
            return 200, {"data": self.posting(path, data), "error": {"code": "ok"}}
        if data.get("client_secret") != TIKTOK_SECRET:
            return 401, {"error": "invalid_client", "error_description": "x"}
        if path == "/v2/oauth/revoke/":
            self.revoked.append(data["token"])
            return 200, b""
        if data["grant_type"] == "refresh_token":
            if data["refresh_token"] != f"renova-{self.generation}" or not self.refresh_valid:
                return 400, {"error": "invalid_grant", "error_description": "x"}
            # A renovação troca os dois: o par anterior deixa de valer.
            self.generation += 1
            self.access_valid = True
        else:
            digest = hashlib.sha256(data["code_verifier"].encode()).hexdigest()
            good = data["code"] == "codigo-bom" and data["redirect_uri"] == self.redirect_uri
            if not good or digest != self.challenge:
                return 400, {"error": "invalid_request", "error_description": "x"}
        return 200, {
            "access_token": f"acesso-{self.generation}",
            "refresh_token": f"renova-{self.generation}",
            "expires_in": self.expires_in,
            "refresh_expires_in": 31_536_000,
            "open_id": "abc",
            "scope": self.tiktok_scopes,
            "token_type": "Bearer",
        }

    def posting(self, path: str, data: dict) -> dict:
        if "creator_info" in path:
            return {
                "creator_nickname": "Loja Teste",
                "privacy_level_options": self.privacy,
                "comment_disabled": False,
                "duet_disabled": True,
                "stitch_disabled": False,
                "max_video_post_duration_sec": 300,
            }
        if "status/fetch" in path:
            return self.tiktok_status
        self.drafts.append(data | {"caminho": path})
        key = f"envio{len(self.drafts)}"
        return {"publish_id": key, "upload_url": f"{self.url}/envio/{key}"}
