"""Vídeo pronto: envio em partes, conferência, produto, descrição, publicação simulada.

A rede é simulada (tests/fake_networks.py). Isto não prova a publicação real.
"""

import hashlib
import shutil
import uuid
from types import SimpleNamespace

import pytest
from sqlalchemy import text

from app.core.database import get_engine
from app.core.http import MAX_VIDEO_PART_BYTES
from app.modules.uploads import convert, service
from tests.samples import clip, generate
from tests.test_connections import networks  # noqa: F401  (fixture)
from tests.test_posts import add_link, approve
from tests.test_publishing import ask, connect, net, sql, switch, work  # noqa: F401  (fixture)

URL = "/api/v1/uploads"
OCTETS = {"Content-Type": "application/octet-stream"}


@pytest.fixture
def queue(monkeypatch):
    sent = []
    monkeypatch.setattr(service, "_dispatch", sent.append)
    return sent


@pytest.fixture(scope="session")
def good():
    """MP4 vertical que as redes já aceitam: 4 segundos, com som."""
    return clip("mp4", 4, "360x640", "teal", 440)


def begin(api, content, name="meu video.mp4", **changes):
    payload = {
        "filename": name,
        "size_bytes": len(content),
        "modified": 1,
        "rights_confirmed": True,
    }
    return api.post(URL, json=payload | changes)


def part(api, upload_id, offset, content):
    return api.put(
        f"{URL}/{upload_id}/parts", params={"offset": offset}, content=content, headers=OCTETS
    )


def send(api, content, name="meu video.mp4", size=service.PART_BYTES):
    upload = begin(api, content, name).json()
    for offset in range(0, len(content), size):
        response = part(api, upload["id"], offset, content[offset : offset + size])
        assert response.status_code == 200, response.text
    response = api.post(f"{URL}/{upload['id']}/complete")
    assert response.status_code == 200, response.text
    return response.json()


@pytest.fixture
def upload(api, db, queue):
    """Envia e prepara, como o worker faria."""

    def _make(content, name="meu video.mp4"):
        sent = send(api, content, name)
        assert queue[-1] == uuid.UUID(sent["id"])
        service.process(db, queue[-1])
        return api.get(f"{URL}/{sent['id']}").json()

    return _make


def choose(api, upload_id, product):
    return api.put(f"{URL}/{upload_id}/product", json={"product_id": product["id"]})


# --- envio ---


def test_valid_video_arrives_whole_and_keeps_its_quality(api, upload, good, video_dir):
    sent = upload(good)
    assert (sent["status"], sent["error_message"]) == ("ready", None)
    assert sent["converted"] is False
    assert sent["title"] == "meu video"
    result = sent["result"]
    assert (result["width"], result["height"], result["has_sound"]) == (360, 640, True)
    assert 3900 <= result["duration_ms"] <= 4100
    # O arquivo enviado fica intacto ao lado do pronto.
    assert (video_dir / f"{sent['id']}.envio").read_bytes() == good
    content = api.get(f"{URL}/{sent['id']}/file").content
    assert hashlib.sha256(content).hexdigest() == result["sha256"]
    assert content.index(b"moov") < content.index(b"mdat")


def test_drop_in_the_middle_continues_where_it_stopped(api, queue, good, video_dir):
    started = begin(api, good).json()
    half = len(good) // 2
    assert part(api, started["id"], 0, good[:half]).json()["received_bytes"] == half
    # Reabrir a página e escolher o mesmo arquivo devolve o mesmo envio.
    resumed = begin(api, good).json()
    assert (resumed["id"], resumed["received_bytes"]) == (started["id"], half)
    # Outro arquivo não se mistura com ele.
    assert begin(api, good, modified=2).json()["id"] != started["id"]
    assert api.post(f"{URL}/{started['id']}/complete").status_code == 409
    # A resposta de uma parte se perdeu e ela veio de novo: nada é gravado duas vezes.
    assert part(api, started["id"], 0, good[:half]).json()["received_bytes"] == half
    assert part(api, started["id"], half, good[half:]).json()["received_bytes"] == len(good)
    assert queue == []
    assert api.post(f"{URL}/{started['id']}/complete").json()["status"] == "queued"
    assert (video_dir / f"{started['id']}.envio").read_bytes() == good
    # Clicar de novo em concluir não prepara duas vezes.
    api.post(f"{URL}/{started['id']}/complete")
    assert len(queue) == 1


def test_lost_file_restarts_the_count(api, queue, good, video_dir):
    started = begin(api, good).json()
    part(api, started["id"], 0, good[:1000])
    (video_dir / f"{started['id']}.envio").unlink()
    assert part(api, started["id"], 1000, good[1000:]).json()["received_bytes"] == 0
    assert part(api, started["id"], 0, good).json()["received_bytes"] == len(good)


def test_limits_are_checked_before_and_during_the_upload(api, queue, good, monkeypatch):
    limit = service.MAX_BYTES
    assert begin(api, good, size_bytes=limit).status_code == 201
    refused = begin(api, good, size_bytes=limit + 1)
    assert refused.status_code == 422
    assert "300 MB" in refused.json()["detail"][0]["msg"]
    started = begin(api, good, size_bytes=1000).json()
    assert part(api, started["id"], 0, good[:1001]).status_code == 422
    too_big = part(api, started["id"], 0, b"0" * (MAX_VIDEO_PART_BYTES + 1))
    assert too_big.status_code == 413
    assert begin(api, good, rights_confirmed=False).status_code == 422
    usage = SimpleNamespace(free=service.FREE_MARGIN)
    monkeypatch.setattr(service.shutil, "disk_usage", lambda _: usage)
    full = begin(api, good, modified=9)
    assert (full.status_code, "espaço" in full.json()["detail"]) == (409, True)


@pytest.mark.parametrize("name", ["foto.jpg", "texto.mp4", "som.mp3", "filme.avi"])
def test_incompatible_format_is_refused_at_the_first_part(api, queue, video_dir, name):
    content = {
        "foto.jpg": b"\xff\xd8\xff\xe0" + b"0" * 500,
        "texto.mp4": b"#EXTM3U\nfile:///etc/passwd\n" * 20,
        "som.mp3": b"ID3" + b"0" * 500,
        "filme.avi": b"RIFF0000AVI LIST" + b"0" * 500,
    }[name]
    started = begin(api, content, name).json()
    refused = part(api, started["id"], 0, content)
    assert refused.status_code == 422
    assert "MP4, MOV ou WebM" in refused.json()["detail"][0]["msg"]
    assert list(video_dir.iterdir()) == []
    assert api.get(URL).json()["total"] == 0


def test_damaged_files_explain_and_can_be_retried(api, db, upload, good, queue):
    # Cortado no meio, com o índice no começo: abre, mas acaba antes.
    fast = generate(
        "mp4",
        *("-f", "lavfi", "-i", "testsrc2=s=360x640:r=30:d=8"),
        *("-c:v", "libx264", "-pix_fmt", "yuv420p", "-movflags", "+faststart"),
    )
    cut = upload(fast[: len(fast) // 2])
    assert (cut["status"], cut["file_available"]) == ("failed", False)
    assert "incompleto ou danificado" in cut["error_message"]
    # Sem o índice, nem abre.
    broken = upload(good[: len(good) // 2], "outro.mp4")
    assert "danificado" in broken["error_message"]
    before = len(queue)
    assert api.post(f"{URL}/{cut['id']}/retry").json()["status"] == "queued"
    assert len(queue) == before + 1
    assert api.post(f"{URL}/{cut['id']}/retry").status_code == 409


def test_short_and_long_videos_are_refused(upload, good, monkeypatch):
    assert "3 segundos" in upload(clip("mp4", 1, "360x640"))["error_message"]
    monkeypatch.setattr(convert, "MAX_SECONDS", 3.5)
    assert "passa de" in upload(good, "longo.mp4")["error_message"]
    only_sound = generate("mp4", "-f", "lavfi", "-i", "sine=d=4", "-c:a", "aac")
    assert "imagem" in upload(only_sound, "som.mp4")["error_message"]


def test_phone_hdr_rotated_and_webm_become_compatible(tmp_path, upload, api):
    phone = generate(
        "mov",
        *("-f", "lavfi", "-i", "testsrc2=s=1920x1440:r=30:d=3.2"),
        *("-f", "lavfi", "-i", "sine=d=3.2"),
        *("-c:v", "libx265", "-preset", "ultrafast", "-pix_fmt", "yuv420p10le", "-tag:v", "hvc1"),
        *("-color_primaries", "bt2020", "-color_trc", "arib-std-b67", "-colorspace", "bt2020nc"),
        *("-c:a", "aac"),
    )
    source, turned = tmp_path / "a.mov", tmp_path / "b.mov"
    source.write_bytes(phone)
    convert.ffmpeg.run(
        ["-display_rotation", "90", "-i", str(source), "-c", "copy", str(turned)], timeout=60
    )
    sent = upload(turned.read_bytes(), "IMG_0001.MOV")
    assert (sent["status"], sent["converted"]) == ("ready", True), sent["error_detail"]
    assert (sent["result"]["width"], sent["result"]["height"]) == (1080, 1440)
    web = generate(
        "webm",
        *("-f", "lavfi", "-i", "testsrc2=s=361x641:r=15:d=3.2"),
        *("-c:v", "libvpx", "-deadline", "realtime"),
    )
    sent = upload(web, "tela.webm")
    assert (sent["status"], sent["converted"]) == ("ready", True), sent["error_detail"]
    assert sent["result"]["has_sound"] is False
    target = tmp_path / "c.mp4"
    target.write_bytes(api.get(f"{URL}/{sent['id']}/file").content)
    final = convert.read(convert.ffmpeg.describe(target, "video/mp4"))
    assert convert.is_ready(final, "video/mp4")


def test_interrupted_work_is_explained_and_lost_messages_return(api, db, upload, good, queue):
    sent = send(api, good)
    sql("UPDATE uploaded_videos SET heartbeat_at = now() - interval '11 minutes'")
    service.recover(db)
    assert queue == [uuid.UUID(sent["id"])] * 2
    sql(
        "UPDATE uploaded_videos SET status = 'processing',"
        " heartbeat_at = now() - interval '4 minutes'"
    )
    assert service.recover(db) == 1
    failed = api.get(f"{URL}/{sent['id']}").json()
    assert (failed["status"], "interrompido" in failed["error_message"]) == ("failed", True)
    api.post(f"{URL}/{sent['id']}/retry")
    service.process(db, queue[-1])
    assert api.get(f"{URL}/{sent['id']}").json()["status"] == "ready"


def test_deleting_during_the_work_stops_it(api, db, good, queue, video_dir, monkeypatch):
    sent = send(api, good)
    real = service.prepare

    def slow(*args):
        done = real(*args)
        assert api.delete(f"{URL}/{sent['id']}").status_code == 204
        return done

    monkeypatch.setattr(service, "prepare", slow)
    service.process(db, queue[-1])
    assert list(video_dir.iterdir()) == []
    assert api.get(f"{URL}/{sent['id']}").json()["deleted_at"]


def test_same_file_twice_is_pointed_out(upload, good):
    first, second = upload(good), upload(good, "copia.mp4")
    assert (first["same_as"], second["same_as"]) == (None, first["id"])


# --- produto e descrição ---


def test_video_waits_for_a_product_and_is_linked_later(api, upload, good, make_product):
    sent = upload(good)
    assert (sent["product"], sent["file_available"]) == (None, True)
    path = f"{URL}/{sent['id']}"
    body = {"networks": ["instagram"], "caption": "Oi", "hashtags": []}
    assert api.post(f"{path}/description", json={}).status_code == 409
    assert api.post(f"{path}/posts", json=body).status_code == 409
    product = make_product()
    assert choose(api, sent["id"], product).json()["product"]["id"] == product["id"]
    [job] = api.get("/api/v1/video-jobs", params={"product_id": product["id"]}).json()["items"]
    assert (job["id"], job["kind"], job["file_available"]) == (sent["id"], "export", True)
    # Sem rascunho, dá para corrigir a escolha.
    other = make_product(name="Outro produto", product_url="https://shopee.com.br/x-i.1.99")
    assert choose(api, sent["id"], other).json()["product"]["id"] == other["id"]
    history = api.get("/api/v1/history", params={"product_id": other["id"]}).json()["items"]
    assert history[0]["changes"]["product"]["to"] == "Outro produto"


def test_product_chosen_while_it_is_prepared(api, db, good, queue, make_product):
    sent, product = send(api, good), make_product()
    assert choose(api, sent["id"], product).status_code == 200
    service.process(db, queue[-1])
    jobs = api.get("/api/v1/video-jobs", params={"product_id": product["id"]}).json()
    assert [job["id"] for job in jobs["items"]] == [sent["id"]]


def test_uploaded_video_is_not_opened_as_a_studio_video(api, upload, good, make_product):
    sent = upload(good)
    choose(api, sent["id"], make_product())
    path = f"/api/v1/videos/{sent['id']}"
    for response in (
        api.get(path),
        api.delete(path),
        api.post(f"{path}/jobs", json={"kind": "export"}),
        api.post(f"{path}/versions"),
    ):
        assert (response.status_code, "enviado pronto" in response.text) == (409, True)
    [listed] = api.get("/api/v1/videos").json()["items"]
    assert listed["origin"] == "upload"
    assert api.get(f"/api/v1/video-jobs/{sent['id']}/subtitles").text == ""


def test_description_uses_the_product_and_what_the_person_said(
    api, upload, good, make_product, monkeypatch
):
    sent = upload(good)
    product = make_product(features=["Bateria de 20 horas", "Cabo USB-C"])
    choose(api, sent["id"], product)
    path = f"{URL}/{sent['id']}/description"
    plain = api.post(path, json={}).json()
    assert "Bateria de 20 horas" in plain["caption"]
    assert "Publicidade" in plain["caption"]
    assert "No vídeo" not in plain["caption"]
    assert plain["hashtags"]
    told = api.post(path, json={"about": "abro a caixa e ligo o fone.", "variant": 1}).json()
    assert "No vídeo: abro a caixa e ligo o fone." in told["caption"]
    assert told["caption"].split("\n")[0] != plain["caption"].split("\n")[0]
    assert api.get(f"{URL}/{sent['id']}").json()["caption"] == told["caption"]
    # Um leitor de vídeo futuro só entra quando a pessoa não escreveu nada.
    reader = SimpleNamespace(describe=lambda path: "um fone sobre a mesa")
    monkeypatch.setattr(service, "watcher", lambda: reader)
    assert "um fone sobre a mesa" in api.post(path, json={}).json()["caption"]


# --- publicação simulada ---


@pytest.fixture
def prepared(api, upload, good, make_product):
    def _make(networks=("instagram",)):  # noqa: F811
        sent, product = upload(good), make_product(features=["Bateria de 20 horas"])
        link = add_link(api, product)
        choose(api, sent["id"], product)
        described = api.post(f"{URL}/{sent['id']}/description", json={}).json()
        body = {"networks": list(networks), "link_id": link["id"], **described}
        response = api.post(f"{URL}/{sent['id']}/posts", json=body)
        assert response.status_code == 201, response.text
        drafts = [
            api.get(f"/api/v1/post-drafts/{item['id']}").json() for item in response.json()["posts"]
        ]
        return sent, drafts, body

    return _make


def test_prepare_creates_one_reviewable_draft_per_network(api, prepared):
    sent, drafts, body = prepared(("instagram", "tiktok"))
    assert [draft["network"] for draft in drafts] == ["instagram", "tiktok"]
    for draft in drafts:
        assert (draft["status"], draft["problems"]) == ("draft", [])
        assert draft["caption"] == body["caption"]
    # Nada foi pedido à rede.
    assert api.get("/api/v1/publications").json()["total"] == 0
    path = f"{URL}/{sent['id']}"
    assert api.post(f"{path}/posts", json=body).status_code == 422
    assert api.delete(path).status_code == 409


def test_simulated_publication_shows_each_step(api, net, prepared):  # noqa: F811
    sent, [draft], _ = prepared()
    [account] = connect(api, net, "instagram")["connections"]
    switch(api)
    post = approve(api, draft)
    assert ask(api, account, post).status_code == 201

    def seen():
        [item] = api.get(f"{URL}/{sent['id']}").json()["posts"]
        return item["status"], item["publication"]["status"]

    assert seen() == ("approved", "waiting")
    work()
    assert seen() == ("approved", "published")
    # Nem pelo mesmo rascunho, nem por outro com o mesmo vídeo.
    again = ask(api, account, post)
    assert (again.status_code, "já tem uma publicação" in again.text) == (409, True)


def test_package_carries_the_sent_video(api, prepared):
    import io
    import zipfile

    sent, [draft], _ = prepared()
    approve(api, draft)
    response = api.get("/api/v1/post-drafts/export", params={"id": draft["id"]})
    with zipfile.ZipFile(io.BytesIO(response.content)) as archive:
        names = {name.rsplit("/", 1)[1]: name for name in archive.namelist()}
        assert set(names) == {"video.mp4", "legenda.txt", "link-de-afiliado.txt", "leia-me.txt"}
        video = archive.read(names["video.mp4"])
        assert hashlib.sha256(video).hexdigest() == sent["result"]["sha256"]
        assert "o vídeo que você enviou" in archive.read(names["leia-me.txt"]).decode()


def test_uploads_require_login(new_client, api, upload, good):
    sent = upload(good)
    stranger = new_client()
    path = f"{URL}/{sent['id']}"
    for response in (
        stranger.get(URL),
        stranger.get(f"{path}/file"),
        stranger.delete(path),
        begin(stranger, good),
        part(stranger, sent["id"], 0, b"x" * 1000),
    ):
        assert response.status_code == 401
    # Sem sessão, nem a parte grande é aceita.
    assert part(stranger, sent["id"], 0, b"x" * (2 * 1024 * 1024)).status_code == 413


def test_app_cannot_delete_records():
    with get_engine().begin() as connection:
        for table in ("uploaded_videos", "retention_settings"):
            allowed = connection.scalar(
                text("SELECT has_table_privilege(current_user, :table, 'DELETE')"),
                {"table": table},
            )
            assert allowed is False


def test_three_hundred_megabytes_arrive_in_parts(api, queue, good, video_dir):
    """O maior arquivo aceito, parte por parte, sem ocupar a memória com ele inteiro."""
    filler = service.MAX_BYTES - len(good) - 8
    started = begin(api, good, "grande.mp4", size_bytes=service.MAX_BYTES).json()
    size, offset = service.PART_BYTES, 0
    # Um bloco "free" no fim é válido em MP4 e deixa o arquivo no tamanho do teste.
    head = good + filler.to_bytes(4, "big") + b"free"
    while offset < service.MAX_BYTES:
        length = min(size, service.MAX_BYTES - offset)
        chunk = head[offset : offset + length].ljust(length, b"\0")
        response = part(api, started["id"], offset, chunk)
        assert response.status_code == 200, response.text
        offset = response.json()["received_bytes"]
    assert (video_dir / f"{started['id']}.envio").stat().st_size == service.MAX_BYTES
    assert api.post(f"{URL}/{started['id']}/complete").json()["status"] == "queued"
    shutil.rmtree(video_dir)
    video_dir.mkdir()


def test_silence_is_fine(upload):
    assert upload(clip("mp4", 3.5, "360x640"))["result"]["has_sound"] is False
