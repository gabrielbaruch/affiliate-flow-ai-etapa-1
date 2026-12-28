"""Rascunhos para TikTok e Instagram: edição, aprovação e pacote para publicação manual."""

import hashlib
import io
import json
import uuid
import zipfile
from datetime import UTC, datetime

import pytest
from sqlalchemy import text

from app.modules.video.models import VideoJob
from tests.samples import photo
from tests.test_video import add_media, create, make_content, saved

URL = "/api/v1/post-drafts"
VIDEO_BYTES = b"conteudo do mp4 aprovado" * 1000


def add_link(api, product, url="https://s.shopee.com.br/abc123"):
    response = api.post(
        f"/api/v1/products/{product['id']}/affiliate-links",
        json={"url": url, "official_confirmed": True},
    )
    assert response.status_code == 201, response.text
    return response.json()


@pytest.fixture
def make_export(api, db, video_dir):
    """Um MP4 final já pronto. A renderização real é testada em test_video_render.py."""

    def _make(product, kind="export", status="succeeded", caption="Bateria grande.", **overrides):
        media = add_media(api, photo(), title="Foto", product_ids=[product["id"]], **overrides)
        video = create(api, product)
        scenes = [video["spec"]["scenes"][0] | {"media_id": media["id"], "caption": caption}]
        video = saved(api, video, scenes=scenes)
        job = VideoJob(
            id=uuid.uuid4(),
            video_id=uuid.UUID(video["id"]),
            kind=kind,
            status=status,
            progress=100,
            revision=video["revision"],
            spec=video["spec"],
            media=[
                {
                    "id": media["id"],
                    "title": media["title"],
                    "license": media["license"],
                    "attribution": media["attribution"],
                }
            ],
            sha256=hashlib.sha256(VIDEO_BYTES).hexdigest(),
            size_bytes=len(VIDEO_BYTES),
            width=1080,
            height=1920,
            duration_ms=4000,
            has_sound=False,
            finished_at=datetime.now(UTC),
            error_message="Falhou." if status == "failed" else None,
        )
        db.add(job)
        db.commit()
        (video_dir / f"{job.id}.mp4").write_bytes(VIDEO_BYTES)
        return {"id": str(job.id), "video": video, "media": media}

    return _make


def new_posts(api, product, networks=("instagram",), **overrides):
    payload = {"product_id": product["id"], "networks": list(networks)} | overrides
    response = api.post(URL, json=payload)
    assert response.status_code == 201, response.text
    return response.json()


def put(api, post, **changes):
    payload = {
        "base_revision": post["revision"],
        "title": post["title"],
        "video_job_id": post["video_job"] and post["video_job"]["id"],
        "link_id": post["link"] and post["link"]["id"],
        "caption": post["caption"],
        "hashtags": post["hashtags"],
    }
    return api.put(f"{URL}/{post['id']}", json=payload | changes)


def edited(api, post, **changes):
    response = put(api, post, **changes)
    assert response.status_code == 200, response.text
    return response.json()


def review(api, post, action, **extra):
    payload = {"action": action, "base_revision": post["revision"]} | extra
    return api.post(f"{URL}/{post['id']}/review", json=payload)


def approve(api, post):
    for action in ("submit", "approve"):
        response = review(api, post, action)
        assert response.status_code == 200, response.text
    return response.json()


def export(api, *posts):
    return api.get(f"{URL}/export", params={"id": [post["id"] for post in posts]})


@pytest.fixture
def ready(api, make_product, make_export):
    """Rascunho completo, com vídeo, link e legenda, ainda não enviado para revisão."""

    def _make(networks=("instagram",), **overrides):
        product = make_product()
        job = make_export(product)
        suffix = uuid.uuid4().hex[:8]
        link = add_link(api, product, f"https://s.shopee.com.br/{suffix}")
        posts = new_posts(api, product, networks, video_job_id=job["id"], link_id=link["id"])
        fields = {"caption": "Conheça o fone. Link de afiliado.", "hashtags": ["publi", "#fone"]}
        return [edited(api, post, **(fields | overrides)) for post in posts], job, link, product

    return _make


# --- criação e edição ---


def test_one_draft_per_network_from_saved_content(api, make_product, make_export):
    product = make_product(features=["Bateria de 20 horas", "Cor preta"])
    job, link = make_export(product), add_link(api, product)
    content = make_content(api, product)
    posts = new_posts(
        api,
        product,
        ("tiktok", "instagram"),
        content_id=content["id"],
        video_job_id=job["id"],
        link_id=link["id"],
    )
    assert {post["network"] for post in posts} == {"tiktok", "instagram"}
    for post in posts:
        assert (post["status"], post["revision"]) == ("draft", 1)
        assert post["caption"] == content["current"]["caption"]
        assert post["hashtags"] == content["current"]["hashtags"]
        assert post["video_job"]["id"] == job["id"]
        assert post["link"]["url"] == link["url"]
        assert post["product"]["id"] == product["id"]
        assert post["problems"] == post["issues"] == []
    # Editar um não muda o outro.
    edited(api, posts[0], caption="Outro texto. Link de afiliado.")
    assert api.get(f"{URL}/{posts[1]['id']}").json()["caption"] == content["current"]["caption"]


def test_empty_draft_lists_what_is_missing(api, make_product):
    post = new_posts(api, make_product())[0]
    joined = " ".join(post["problems"])
    for missing in ("Escolha o vídeo", "Escolha o link", "Escreva a legenda"):
        assert missing in joined
    response = review(api, post, "submit")
    assert response.status_code == 409 and "Escolha o vídeo" in response.text


def test_text_is_shown_as_it_will_be_pasted(ready):
    (post,), *_ = ready()
    assert post["text"] == "Conheça o fone. Link de afiliado.\n\n#publi #fone"
    assert post["text_length"] == len(post["text"])


def test_length_counts_emoji_like_the_networks_and_blocks_long_text(api, ready):
    (post,), *_ = ready()
    post = edited(api, post, caption="publi " + "😀" * 1100, hashtags=[])
    assert post["text_length"] == 2206
    assert any("O máximo é 2200" in problem for problem in post["problems"])
    assert review(api, post, "submit").status_code == 409


def test_many_hashtags_and_urls_only_warn(api, ready):
    (post,), *_ = ready()
    tags = ["publi", *(f"tag{letter}" for letter in "abcde")]
    post = edited(api, post, caption="Veja https://exemplo.com publi", hashtags=tags)
    assert post["problems"] == []
    assert len(post["warnings"]) == 2 and "6 hashtags" in post["warnings"][0]


@pytest.mark.parametrize(
    "caption", ["Testei e amei. Publi", "O melhor fone. Publi", "Conheça o fone."]
)
def test_unsupported_claims_and_missing_disclosure_need_confirmation(api, ready, caption):
    (post,), *_ = ready()
    response = put(api, post, caption=caption, hashtags=[])
    assert response.status_code == 422 and "alertas" in response.text
    assert api.get(f"{URL}/{post['id']}").json()["caption"] == post["caption"]
    post = edited(api, post, caption=caption, hashtags=[], claims_confirmed=True)
    assert post["issues"] and post["problems"] == []


def test_references_must_belong_to_the_product(api, make_product, make_export):
    product, other = make_product(), make_product()
    post = new_posts(api, product)[0]
    foreign_job, foreign_link = make_export(other), add_link(api, other)
    preview = make_export(product, kind="preview")
    failed = make_export(product, status="failed")
    for job in (foreign_job, preview, failed, {"id": str(uuid.uuid4())}):
        assert put(api, post, video_job_id=job["id"]).status_code == 422
    assert put(api, post, link_id=foreign_link["id"]).status_code == 422
    payload = {"product_id": product["id"], "networks": ["tiktok"]}
    content = make_content(api, other, "presentation")
    assert api.post(URL, json=payload | {"content_id": content["id"]}).status_code == 422
    assert api.post(URL, json=payload | {"networks": []}).status_code == 422
    assert api.post(URL, json=payload | {"networks": ["youtube"]}).status_code == 422


def test_stale_tab_cannot_overwrite_or_decide(api, ready):
    (post,), *_ = ready()
    newer = edited(api, post, title="Mais novo")
    assert put(api, post, title="Antigo").status_code == 409
    assert review(api, post, "submit").status_code == 409
    assert api.get(f"{URL}/{post['id']}").json()["title"] == newer["title"]


def test_filters_delete_and_restore(api, ready):
    posts, _, _, product = ready(("tiktok", "instagram"))
    tiktok = next(post for post in posts if post["network"] == "tiktok")
    approve(api, tiktok)

    def ids(**params):
        return {item["id"] for item in api.get(URL, params=params).json()["items"]}

    both = {post["id"] for post in posts}
    assert ids() == ids(product_id=product["id"]) == ids(q="fone bluetooth") == both
    assert ids(network="tiktok") == ids(status="approved") == {tiktok["id"]}
    assert ids(q="geladeira") == set()
    assert api.delete(f"{URL}/{tiktok['id']}").status_code == 204
    assert tiktok["id"] not in ids() and ids(deleted=True) == {tiktok["id"]}
    assert export(api, tiktok).status_code == 404
    assert put(api, tiktok).status_code == 404
    assert api.post(f"{URL}/{tiktok['id']}/restore").json()["status"] == "approved"


# --- aprovação ---


def test_approval_flow_and_history(api, ready):
    (post,), *_ = ready()
    assert review(api, post, "approve").status_code == 409  # ainda não foi para revisão
    assert review(api, post, "submit").json()["status"] == "in_review"
    assert review(api, post, "request_changes").status_code == 422  # sem explicar o motivo
    answer = review(api, post, "request_changes", note="Citar a cor.").json()
    assert (answer["status"], answer["review_note"]) == ("changes_requested", "Citar a cor.")

    post = edited(api, post, caption="Fone na cor preta. Link de afiliado.")
    assert (post["status"], post["review_note"]) == ("draft", "Citar a cor.")
    post = approve(api, post)
    assert post["status"] == "approved" and post["approved_at"] and post["review_note"] is None

    events = api.get("/api/v1/history", params={"entity_type": "post_draft"}).json()["items"]
    moves = [e["changes"]["status"]["to"] for e in reversed(events) if "status" in e["changes"]]
    assert moves == ["in_review", "changes_requested", "draft", "in_review", "approved"]
    assert any("review_note" in event["changes"] for event in events)


@pytest.mark.parametrize("field", ["caption", "hashtags", "title", "video_job_id", "link_id"])
def test_any_edit_removes_the_approval(api, ready, make_export, field):
    (post,), _, _, product = ready()
    post = approve(api, post)
    value = {
        "caption": "Outra legenda. Publi",
        "hashtags": ["publi"],
        "title": "Outro título",
        "video_job_id": None,
        "link_id": None,
    }[field]
    changed = edited(api, post, **{field: value})
    assert (changed["status"], changed["approved_at"]) == ("draft", None)
    assert export(api, post).status_code == 409


def test_saving_without_changes_keeps_the_approval(api, ready):
    (post,), *_ = ready()
    post = approve(api, post)
    same = edited(api, post)
    assert (same["status"], same["revision"]) == ("approved", post["revision"])


def test_reopen(api, ready):
    (post,), *_ = ready()
    post = approve(api, post)
    assert review(api, post, "submit").status_code == 409
    assert review(api, post, "reopen").json()["status"] == "draft"
    assert export(api, post).status_code == 409


# --- exportação ---


def test_package_has_organized_files_for_manual_publishing(api, ready):
    posts, _, link, _ = ready(("tiktok", "instagram"))
    posts = [approve(api, post) for post in posts]
    response = export(api, *posts)
    assert response.status_code == 200, response.text
    assert response.headers["content-type"] == "application/zip"
    assert int(response.headers["content-length"]) == len(response.content)
    assert "publicacoes-" in response.headers["content-disposition"]

    archive = zipfile.ZipFile(io.BytesIO(response.content))
    assert archive.testzip() is None
    folders = {name.rsplit("/", 1)[0] for name in archive.namelist()}
    assert {folder.split("/")[0] for folder in folders} == {"tiktok", "instagram"}
    assert len(archive.namelist()) == 10
    for post in posts:
        folder = next(name for name in folders if name.startswith(post["network"]))

        def read(name, folder=folder):
            return archive.read(f"{folder}/{name}")

        assert read("video.mp4") == VIDEO_BYTES
        assert read("legenda.txt").decode() == post["text"] + "\n"
        assert read("link-de-afiliado.txt").decode() == link["url"] + "\n"
        assert "Bateria grande." in read("legendas.srt").decode()
        guide = read("leia-me.txt").decode()
        assert "não publica, não agenda e não envia" in guide
        assert "Fone Bluetooth (Shopee)" in guide
        assert ("TikTok" in guide) == (post["network"] == "tiktok")


def test_package_name_credits_and_missing_subtitles(api, make_product, make_export):
    product = make_product()
    job = make_export(
        product, caption="", origin="stock_library", license="cc_by", attribution="Foto: Ana, CC BY"
    )
    link = add_link(api, product)
    post = new_posts(api, product, video_job_id=job["id"], link_id=link["id"])[0]
    post = edited(api, post, title="../../Título: ação / ção", caption="Publi")
    response = export(api, approve(api, post))
    assert 'filename="instagram-titulo-acao-cao-v2.zip"' in response.headers["content-disposition"]
    archive = zipfile.ZipFile(io.BytesIO(response.content))
    assert len(archive.namelist()) == 4
    assert not any("srt" in name or ".." in name for name in archive.namelist())
    guide = next(name for name in archive.namelist() if name.endswith("leia-me.txt"))
    assert "- Foto: Ana, CC BY" in archive.read(guide).decode()


def test_only_approved_drafts_are_exported(api, ready):
    posts, *_ = ready(("tiktok", "instagram"))
    approved = approve(api, posts[0])
    assert export(api, approved, posts[1]).status_code == 409
    review(api, posts[1], "submit")
    assert export(api, posts[1]).status_code == 409
    assert api.get(f"{URL}/export").status_code == 422
    many = [{"id": str(uuid.uuid4())} for _ in range(11)]
    assert export(api, *many).status_code == 422
    assert export(api, many[0]).status_code == 404


def test_later_changes_block_an_approved_draft(api, ready, db, video_dir):
    (post,), job, link, _ = ready()
    post = approve(api, post)

    def problem():
        response = export(api, post)
        assert response.status_code == 409, response.text
        return response.json()["detail"]

    # Link trocado depois da aprovação.
    path = f"/api/v1/affiliate-links/{link['id']}"
    body = {"url": "https://s.shopee.com.br/novo123", "official_confirmed": True}
    assert api.patch(path, json=body).status_code == 200
    assert "link mudou" in problem()
    post = approve(api, review(api, post, "reopen").json())
    assert export(api, post).status_code == 200

    # Licença vencida.
    db.execute(text("UPDATE media_assets SET license_expires_on = '2020-01-01'"))
    db.commit()
    assert "licença" in problem()
    db.execute(text("UPDATE media_assets SET license_expires_on = NULL"))
    db.commit()

    # Arquivo adulterado e depois apagado.
    file = video_dir / f"{job['id']}.mp4"
    file.write_bytes(b"outro")
    assert "danificado" in problem()
    file.write_bytes(VIDEO_BYTES)
    assert api.delete(f"/api/v1/video-jobs/{job['id']}/file").status_code == 204
    assert "não está mais guardado" in problem()

    assert api.delete(path).status_code == 204
    assert "link de afiliado escolhido foi excluído" in problem()


def test_export_list_filters_final_videos_of_the_product(api, make_product, make_export):
    product, other = make_product(), make_product()
    wanted = make_export(product)
    make_export(product, kind="preview")
    make_export(product, status="failed")
    make_export(other)
    params = {"product_id": product["id"], "kind": "export", "status": "succeeded"}
    items = api.get("/api/v1/video-jobs", params=params).json()["items"]
    assert [item["id"] for item in items] == [wanted["id"]]


def test_drafts_require_login_and_known_origin(api, new_client, ready):
    (post,), *_ = ready()
    approve(api, post)
    stranger = new_client()
    for response in (
        stranger.get(URL),
        stranger.get(f"{URL}/{post['id']}"),
        export(stranger, post),
        review(stranger, post, "reopen"),
    ):
        assert response.status_code == 401 and post["title"] not in response.text
    evil = {"Origin": "http://evil.example"}
    assert api.delete(f"{URL}/{post['id']}", headers=evil).status_code == 403


def test_drafts_themselves_have_no_way_to_publish():
    from app.main import app

    paths = [path for path in app.openapi()["paths"] if "post-drafts" in path]
    assert sorted(path.removeprefix(URL) for path in paths) == [
        "",
        "/export",
        "/{post_id}",
        "/{post_id}/restore",
        "/{post_id}/review",
    ]


def test_starter_caption_comes_from_the_product(api, make_product, make_export):
    product = make_product(name="Fone Azul", features=["Bateria de 20 horas", "Cor preta"])
    link, export = add_link(api, product), make_export(product)
    [post] = new_posts(
        api, product, video_job_id=export["id"], link_id=link["id"], write_caption=True
    )
    assert "Fone Azul" in post["caption"]
    assert "Bateria de 20 horas" in post["caption"]
    assert "link de afiliado" in post["caption"]
    assert "R$" not in post["caption"]
    assert "#publi" in post["hashtags"]
    assert (post["issues"], post["problems"], post["warnings"]) == ([], [], [])


def test_starter_caption_follows_the_studio_choices(api, db, make_product, make_export):
    product = make_product(name="Fone Bluetooth Azul Dobrável", price="129.90")
    export = make_export(product)
    for name, shown in (("Fone Azul", "Fone Azul"), ("O melhor fone do mundo", product["name"])):
        studio = {"inputs": {"name": name, "include_price": True}}
        db.execute(
            text("UPDATE videos SET studio = CAST(:studio AS jsonb) WHERE id = :id"),
            {"studio": json.dumps(studio), "id": export["video"]["id"]},
        )
        db.commit()
        [post] = new_posts(
            api, product, video_job_id=export["id"], write_caption=True, allow_repeated=True
        )
        assert shown in post["caption"]
        assert "R$ 129,90" in post["caption"]
        assert post["issues"] == []


def test_second_draft_of_the_same_video_needs_confirmation(api, make_product, make_export):
    product = make_product()
    data = {"video_job_id": make_export(product)["id"]}
    new_posts(api, product, **data)
    payload = {"product_id": product["id"], "networks": ["instagram", "tiktok"]} | data
    refused = api.post(URL, json=payload)
    assert refused.status_code == 422
    [error] = refused.json()["detail"]
    assert error["loc"][-1] == "allow_repeated"
    assert error["msg"] == "Este vídeo já tem rascunho para Instagram."
    assert api.get(URL).json()["total"] == 1
    new_posts(api, product, networks=("tiktok",), **data)
    new_posts(api, product, allow_repeated=True, **data)
