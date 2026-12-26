"""Achados da auditoria da Etapa 7. Cada teste falhava, ou não existia, antes da correção."""

import threading
import time
import uuid

import pytest
from PIL import Image
from pydantic import ValidationError

from app.core import ffmpeg
from app.core.config import Settings
from app.core.http import MAX_BODY_BYTES, SAFE_METHODS
from app.main import app
from app.modules.auth import passwords
from app.modules.auth.dependencies import session_cookie
from app.modules.auth.rate_limit import _keys
from tests.samples import clip, photo
from tests.test_media import FORM
from tests.test_media import URL as MEDIA

LOGIN = "/api/v1/auth/login"
STRONG = "s" * 64


def chunks(size):
    """Um gerador faz o cliente enviar sem Content-Length (Transfer-Encoding: chunked)."""
    for _ in range(size // 65536 + 1):
        yield b"x" * 65536


def multipart(size):
    head = '--b\r\nContent-Disposition: form-data; name="file"; filename="a"\r\n\r\n'
    yield head.encode()
    yield from chunks(size)
    yield b"\r\n--b--\r\n"


def send_multipart(client, size):
    headers = {"Content-Type": "multipart/form-data; boundary=b"}
    return client.post(MEDIA, content=multipart(size), headers=headers)


# --- tamanho dos envios ---


def test_chunked_body_cannot_skip_the_limit(client):
    headers = {"Content-Type": "application/json"}
    response = client.post(LOGIN, content=chunks(3 * MAX_BODY_BYTES), headers=headers)
    assert response.status_code == 413
    assert response.headers["x-content-type-options"] == "nosniff"


def test_invented_cookie_does_not_allow_large_uploads(new_client, api):
    stranger = new_client()
    stranger.cookies.set("affiliate_session", "inventado")
    assert send_multipart(stranger, 3 * MAX_BODY_BYTES).status_code == 413
    # Com sessão válida o mesmo envio é lido inteiro e recusado só pelo conteúdo.
    assert send_multipart(api, 3 * MAX_BODY_BYTES).status_code == 422
    assert send_multipart(api, 52 * MAX_BODY_BYTES).status_code == 413


def test_logged_out_session_loses_the_upload_limit(api):
    api.post("/api/v1/auth/logout")
    big = {"file": ("a.png", b"x" * 3 * MAX_BODY_BYTES)}
    assert api.post(MEDIA, data=FORM, files=big).status_code == 413


@pytest.mark.parametrize("length", ["-1", "abc", "1e3"])
def test_invalid_content_length(client, length):
    headers = {"Content-Length": length, "Content-Type": "application/json"}
    assert client.post(LOGIN, content=b"{}", headers=headers).status_code == 413


# --- uploads ---


@pytest.mark.parametrize(
    "raw",
    [
        b"<svg xmlns='http://www.w3.org/2000/svg' onload='alert(1)'/>",
        b"<html><script>alert(1)</script></html>",
        b"#EXTM3U\n#EXTINF:1,\nfile:///etc/passwd\n",
        b"GIF89a" + b"\x00" * 50,
        b"%!PS-Adobe-3.0 EPSF-3.0\n%%BoundingBox: 0 0 1 1\n",
        b"\x00\x00\x00\x18ftypmp42" + b"\x00" * 100,
        b"MZ" + b"\x00" * 100,
    ],
)
def test_dangerous_or_fake_files_are_refused(api, raw):
    response = api.post(MEDIA, data=FORM, files={"file": ("foto.jpg", raw, "image/jpeg")})
    assert response.status_code == 422


def test_content_hidden_after_the_image_is_discarded(api):
    raw = photo() + b"<script>alert(1)</script>"
    created = api.post(MEDIA, data=FORM, files={"file": ("../../x.html", raw, "text/html")})
    assert created.status_code == 201, created.text
    served = api.get(f"{MEDIA}/{created.json()['id']}/file")
    assert b"<script>" not in served.content
    assert served.headers["content-type"] == "image/jpeg"
    assert served.headers["x-content-type-options"] == "nosniff"
    assert "sandbox" in served.headers["content-security-policy"]


def test_ffmpeg_refuses_frames_above_the_limit(tmp_path, monkeypatch):
    path = tmp_path / "media"
    path.write_bytes(clip(size="320x240"))
    assert ffmpeg.first_frame_png(path, "video/mp4")
    monkeypatch.setattr(ffmpeg, "MAX_PIXELS", 320 * 240 - 1)
    with pytest.raises((ffmpeg.FfmpegError, OSError)):
        ffmpeg.first_frame_png(path, "video/mp4")


def test_image_library_has_the_security_fixes():
    import PIL

    assert int(PIL.__version__.split(".")[0]) >= 13
    assert Image.MAX_IMAGE_PIXELS


# --- autorização ---


def _routes():
    for path, methods in app.openapi()["paths"].items():
        for method in methods:
            yield method.upper(), path.replace("{", "").replace("}", "")


def test_every_write_refuses_other_origins_even_with_session(api):
    writes = [(method, path) for method, path in _routes() if method not in SAFE_METHODS]
    assert len(writes) > 40
    for method, path in writes:
        for origin in ("https://evil.example", "null", "http://testserver.evil.example"):
            response = api.request(method, path, headers={"Origin": origin})
            assert response.status_code == 403, (method, path, origin)


def test_no_get_route_changes_the_session_or_redirects(api):
    for method, path in _routes():
        if method == "GET":
            response = api.request(method, path, follow_redirects=False)
            assert not 300 <= response.status_code < 400, path
            assert "set-cookie" not in response.headers, path


def test_unknown_ids_are_not_found(api):
    for path, methods in app.openapi()["paths"].items():
        if "get" not in methods:
            continue
        url = path
        for name in ("product_id", "media_id", "video_id", "job_id", "item_id", "entry_id"):
            url = url.replace(f"{{{name}}}", str(uuid.uuid4()))
        if url != path and "{" not in url:
            assert api.get(url).status_code == 404, url


# --- login ---


def test_ipv6_block_shares_one_counter():
    def ip_key(ip):
        return _keys("a@b.c", ip)[1]

    assert ip_key("2001:db8:1:2::1") == ip_key("2001:db8:1:2:ffff::9")
    assert ip_key("2001:db8:1:2::1") != ip_key("2001:db8:1:3::1")
    assert ip_key("203.0.113.7") != ip_key("203.0.113.8")
    assert ip_key("testclient") == "login:ip:testclient"


def test_password_checks_are_limited_in_parallel(monkeypatch):
    running, peak, lock = 0, 0, threading.Lock()

    class SlowHasher:
        def verify(self, *_):
            nonlocal running, peak
            with lock:
                running += 1
                peak = max(peak, running)
            time.sleep(0.05)
            with lock:
                running -= 1
            return True

    monkeypatch.setattr(passwords, "_hasher", SlowHasher())
    threads = [
        threading.Thread(target=passwords.verify_password, args=("h", "s")) for _ in range(12)
    ]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert peak == 4


# --- variáveis de ambiente ---


def production(**changes):
    values = {
        "app_env": "production",
        "cookie_secure": True,
        "allowed_origins": "https://exemplo.com.br",
        "db_password": STRONG,
        "redis_password": STRONG,
    }
    return Settings(**values | changes)


def test_production_settings_are_strict():
    settings = production()
    assert session_cookie(settings).startswith("__Host-")
    for change, message in (
        ({"cookie_secure": False}, "COOKIE_SECURE"),
        ({"allowed_origins": "http://exemplo.com.br"}, "https://"),
        ({"allowed_origins": "https://a.com,http://localhost:3000"}, "https://"),
        ({"allowed_origins": ""}, "https://"),
        ({"allowed_origins": "*"}, "https://"),
        ({"allowed_hosts": "*"}, "curinga"),
        ({"db_password": "__GERAR__"}, "DB_PASSWORD"),
        ({"redis_password": "curta"}, "REDIS_PASSWORD"),
    ):
        with pytest.raises(ValidationError, match=message):
            production(**change)


def test_settings_never_print_passwords():
    assert STRONG not in repr(production()) and STRONG not in str(production())


def test_api_documentation_is_off_in_production(monkeypatch):
    from app import main

    monkeypatch.setattr(main, "get_settings", production)
    paths = {getattr(route, "path", None) for route in main.create_app().routes}
    assert not paths & {"/docs", "/redoc", "/openapi.json"}
