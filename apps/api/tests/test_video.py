"""Montagem, edição, regras de uso da mídia, tarefas e permissões. Sem renderizar."""

import os
import uuid
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import text

from app.modules.video import jobs
from app.modules.video.overlays import drawable_text, split_caption
from app.modules.video.templates import TEMPLATES
from tests.samples import clip, photo, tone
from tests.test_media import metadata, send_proof, upload

URL = "/api/v1/videos"
JOBS = "/api/v1/video-jobs"


@pytest.fixture
def queue(monkeypatch):
    """Guarda o que iria para a fila."""
    sent = []
    monkeypatch.setattr(jobs, "_dispatch", sent.append)
    return sent


def add_media(api, raw, **overrides):
    response = upload(api, raw, **overrides)
    assert response.status_code == 201, response.text
    return response.json()


def create(api, product, **overrides):
    response = api.post(URL, json={"product_id": product["id"]} | overrides)
    assert response.status_code == 201, response.text
    return response.json()


def save(api, video, title=None, revision=None, claims_confirmed=False, **spec):
    payload = {
        "base_revision": revision or video["revision"],
        "title": title or video["title"],
        "spec": video["spec"] | spec,
        "claims_confirmed": claims_confirmed,
    }
    return api.put(f"{URL}/{video['id']}", json=payload)


def saved(api, video, **changes):
    response = save(api, video, **changes)
    assert response.status_code == 200, response.text
    return response.json()


def ask(api, video, kind="preview"):
    return api.post(f"{URL}/{video['id']}/jobs", json={"kind": kind})


def make_content(api, product, model="features"):
    draft = api.post(
        f"/api/v1/products/{product['id']}/content-drafts", json={"model": model, "count": 1}
    ).json()[0]
    payload = draft | {"product_id": product["id"]}
    return api.post("/api/v1/contents", json=payload).json()


# --- montagem com mídia local ---


def test_video_is_assembled_from_saved_content_and_product_media(api, make_product):
    product = make_product(features=["Bateria de 20 horas", "Cor preta"])
    ids = [
        add_media(api, raw, title=title, product_ids=[product["id"]])["id"]
        for raw, title in ((photo(), "Foto"), (clip(), "Clipe"), (tone(), "Áudio"))
    ]
    other = add_media(api, photo("red"), title="De outro produto")
    content = make_content(api, product)
    video = create(api, product, content_id=content["id"], template="card")

    scenes = video["spec"]["scenes"]
    # Só imagens e vídeos do produto, na ordem de envio. Nada é baixado nem escolhido por fora.
    assert [scene["media_id"] for scene in scenes] == [ids[0], ids[1], ids[0], ids[1]]
    assert other["id"] not in str(video["spec"])
    current = content["current"]
    assert (scenes[0]["text"], scenes[-1]["text"]) == (current["hook"], current["cta"])
    assert [scene["caption"] for scene in scenes[1:3]] == ["Bateria de 20 horas.", "Cor preta."]
    script = " ".join((current["hook"], current["script"], current["cta"])).split()
    for scene in scenes:
        assert set(f"{scene['text']} {scene['caption']}".split()) <= set(script)
    assert video["spec"]["disclosure"] is True
    assert video["problems"] == video["issues"] == []


@pytest.mark.parametrize("model", ["presentation", "features", "questions", "checklist", "stories"])
def test_every_script_model_becomes_a_valid_video(api, make_product, model):
    product = make_product(features=["Bateria de 20 horas", "Cor preta"])
    video = create(api, product, content_id=make_content(api, product, model)["id"])
    joined = " ".join(f"{s['text']} {s['caption']}" for s in video["spec"]["scenes"])
    assert "Visual" not in joined and "[" not in joined and "figurinha" not in joined
    assert len(video["spec"]["scenes"]) >= 3
    assert video["problems"] == []


def test_free_script_and_missing_media(api, make_product):
    product = make_product()
    long_text = "Frase com tamanho comum para dividir. " * 20
    fields = {
        "title": "Livre",
        "hook": "Olha este fone",
        "script": f"Primeiro parágrafo.\n\n{long_text}",
        "cta": "Veja no link",
        "caption": "Publicidade",
        "hashtags": [],
    }
    content = api.post("/api/v1/contents", json=fields | {"product_id": product["id"]}).json()
    scenes = create(api, product, content_id=content["id"])["spec"]["scenes"]
    assert [scenes[0]["text"], scenes[-1]["text"]] == ["Olha este fone", "Veja no link"]
    assert all(scene["media_id"] is None for scene in scenes)
    spoken = " ".join(scene["caption"] for scene in scenes)
    assert " ".join(spoken.split()) == f"Primeiro parágrafo. {long_text}".strip()

    too_long = api.post(
        "/api/v1/contents",
        json=fields | {"product_id": product["id"], "script": "Uma frase bem comum. " * 300},
    ).json()
    response = api.post(URL, json={"product_id": product["id"], "content_id": too_long["id"]})
    assert response.status_code == 422
    assert "longo demais" in response.text


def test_content_of_another_product_is_refused(api, make_product):
    content = make_content(api, make_product(), "presentation")
    response = api.post(URL, json={"product_id": make_product()["id"], "content_id": content["id"]})
    assert response.status_code == 422


# --- edição ---


def test_edit_delete_restore_and_history(api, make_product):
    product = make_product()
    video = create(api, product)
    scenes = [{"text": "Primeira", "seconds": 2.5}, {"text": "Segunda", "caption": "Legenda"}]
    edited = saved(api, video, title="Vídeo do fone", scenes=scenes, template="panel")
    assert edited["revision"] == 2
    assert [scene["seconds"] for scene in edited["spec"]["scenes"]] == [2.5, 4]
    # Salvar sem mudar nada não cria versão; salvar sobre versão antiga é recusado.
    assert saved(api, edited)["revision"] == 2
    assert save(api, edited, title="Outro", revision=1).status_code == 409

    path = f"{URL}/{video['id']}"
    assert api.get(URL, params={"q": "video fone"}).json()["total"] == 1
    assert api.delete(path).status_code == 204
    assert save(api, edited, title="Depois").status_code == 404
    assert ask(api, edited).status_code == 404
    assert api.get(URL).json()["total"] == 0
    assert api.get(URL, params={"deleted": True}).json()["total"] == 1
    assert api.post(f"{path}/restore").status_code == 200
    assert api.post(f"{path}/restore").status_code == 409
    events = api.get("/api/v1/history", params={"entity_type": "video"}).json()["items"]
    assert [event["action"] for event in events] == ["restored", "deleted", "updated", "created"]


@pytest.mark.parametrize(
    "spec",
    [
        {"template": "horizontal"},
        {"scenes": []},
        {"scenes": [{"seconds": 0.5}]},
        {"scenes": [{"seconds": 31}]},
        {"scenes": [{"text": "x" * 121}]},
        {"scenes": [{"caption": "x" * 401}]},
        {"scenes": [{"url": "https://exemplo.com.br/video.mp4"}]},
        {"scenes": [{"media_id": "https://exemplo.com.br/video.mp4"}]},
        {"scenes": [{"media_id": str(uuid.uuid4())}]},
        {"scenes": [{}] * 31},
        {"scenes": [{"seconds": 30}] * 7},
        {"narration_id": str(uuid.uuid4())},
        {"soundtrack_volume": 101},
    ],
)
def test_invalid_specs_are_refused(api, make_product, spec):
    video = create(api, make_product())
    assert save(api, video, **spec).status_code == 422
    assert api.get(f"{URL}/{video['id']}").json()["revision"] == 1


def test_media_goes_only_where_it_fits(api, make_product):
    video = create(api, make_product())
    image, sound = add_media(api, photo()), add_media(api, tone())
    assert save(api, video, scenes=[{"media_id": sound["id"]}]).status_code == 422
    assert save(api, video, narration_id=image["id"]).status_code == 422
    assert save(api, video, soundtrack_id=image["id"]).status_code == 422
    assert save(api, video, narration_id=sound["id"], soundtrack_id=sound["id"]).status_code == 200


def test_unsupported_claims_need_confirmation(api, make_product, queue):
    video = create(api, make_product())
    scenes = [{"text": "Testei e aprovei", "caption": "Custa R$ 9,90"}]
    refused = save(api, video, scenes=scenes)
    assert refused.status_code == 422
    assert refused.json()["detail"][0]["loc"][-1] == "claims_confirmed"
    confirmed = saved(api, video, scenes=scenes, claims_confirmed=True)
    assert {issue["kind"] for issue in confirmed["issues"]} == {"experience", "number"}
    assert confirmed["problems"] == []
    # Tirar o aviso de publicidade também pede confirmação.
    clean = saved(api, confirmed, scenes=[{"text": "Conheça o fone"}])
    assert clean["issues"] == []
    assert save(api, clean, disclosure=False).status_code == 422


def test_confirmation_is_lost_when_product_data_changes_an_unconfirmed_video(
    api, make_product, queue
):
    product = make_product(price="100.00")
    video = saved(api, create(api, product), scenes=[{"text": "Por R$ 100,00"}])
    assert ask(api, video).status_code == 202
    api.patch(f"/api/v1/products/{product['id']}", json={"price": "150.00"})
    current = api.get(f"{URL}/{video['id']}").json()
    assert current["issues"][0]["kind"] == "number"
    assert ask(api, video, "export").status_code == 409
    # Confirmar sem editar resolve, sem criar versão.
    again = saved(api, current, claims_confirmed=True)
    assert (again["revision"], again["problems"]) == (current["revision"], [])


# --- direito de uso ---


def test_soundtrack_requires_license_proof(api, make_product, queue):
    music = add_media(api, tone(), origin="stock_library", license="commercial_license")
    video = saved(api, create(api, make_product()), soundtrack_id=music["id"])
    assert "comprovante" in video["problems"][0]
    refused = ask(api, video)
    assert refused.status_code == 409
    assert "comprovante" in refused.json()["detail"]
    assert queue == []

    send_proof(api, music["id"])
    assert api.get(f"{URL}/{video['id']}").json()["problems"] == []
    assert ask(api, video).status_code == 202
    assert len(queue) == 1


def test_expired_or_deleted_media_blocks_rendering(api, make_product, queue, db):
    image = add_media(api, photo(), title="Foto A", license_expires_on="2099-12-31")
    video = saved(api, create(api, make_product()), scenes=[{"media_id": image["id"]}])
    db.execute(text("UPDATE media_assets SET license_expires_on = '2020-01-01'"))
    db.commit()
    assert "venceu" in ask(api, video).json()["detail"]
    api.delete(f"/api/v1/media/{image['id']}")
    assert "excluída" in ask(api, video).json()["detail"]
    assert queue == []


def test_narration_longer_than_scenes_and_cut_past_the_end(api, make_product, queue):
    voice = add_media(api, tone(seconds=4))
    film = add_media(api, clip(seconds=2))
    scenes = [{"media_id": film["id"], "clip_start": 2.5, "seconds": 2}]
    video = saved(api, create(api, make_product()), scenes=scenes, narration_id=voice["id"])
    assert len(video["problems"]) == 2
    assert "4,0 s" in " ".join(video["problems"])
    fixed = saved(
        api, video, scenes=[{"media_id": film["id"], "seconds": 4}], narration_id=voice["id"]
    )
    assert fixed["problems"] == []


def test_older_uploads_are_measured_on_first_use(api, make_product, db):
    """Mídias da Etapa 3 não têm duração nem miniatura gravadas."""
    film = add_media(api, clip(seconds=2))
    db.execute(text("UPDATE media_assets SET duration_ms = NULL, width = NULL, thumbnail = NULL"))
    db.commit()
    video = saved(api, create(api, make_product()), scenes=[{"media_id": film["id"]}])
    assert video["media"][0]["duration_ms"] == 2000
    assert api.get(f"/api/v1/media/{film['id']}/file?size=thumb").status_code == 200
    renamed = metadata(api.get(f"/api/v1/media/{film['id']}").json(), title="Clipe")
    assert api.put(f"/api/v1/media/{film['id']}", json=renamed).status_code == 200


# --- tarefas ---


def test_one_active_job_per_kind_and_cancel(api, make_product, queue):
    video = create(api, make_product())
    job = ask(api, video).json()
    assert (job["status"], job["progress"], job["file_available"]) == ("queued", 0, False)
    assert ask(api, video).status_code == 409
    assert ask(api, video, "export").status_code == 202
    assert ask(api, video, "gif").status_code == 422

    path = f"{JOBS}/{job['id']}"
    assert api.post(f"{path}/cancel").json()["status"] == "canceled"
    assert api.post(f"{path}/cancel").status_code == 409
    assert ask(api, video).status_code == 202
    assert api.get(f"{path}/file").status_code == 404
    assert api.delete(f"{path}/file").status_code == 404
    assert api.get(JOBS, params={"video_id": video["id"]}).json()["total"] == 3
    assert api.get(JOBS, params={"status": "canceled"}).json()["total"] == 1


def test_canceled_job_is_not_run(api, make_product, queue, db):
    job = ask(api, create(api, make_product())).json()
    api.post(f"{JOBS}/{job['id']}/cancel")
    jobs.run_job(db, uuid.UUID(job["id"]))
    assert api.get(f"{JOBS}/{job['id']}").json()["status"] == "canceled"


def test_queue_outage_is_recorded_as_failure(api, make_product, monkeypatch):
    def broken(_):
        raise ConnectionError("redis://:senha-secreta@redis")

    monkeypatch.setattr(jobs, "_dispatch", broken)
    video = create(api, make_product())
    job = ask(api, video)
    assert job.json()["status"] == "failed"
    assert "fora do ar" in job.json()["error_message"]
    assert "senha-secreta" not in job.text
    assert ask(api, video).status_code == 202


def test_recovery_of_interrupted_and_forgotten_jobs(api, make_product, queue, db, video_dir):
    video = create(api, make_product())
    lost, forgotten = ask(api, video).json(), ask(api, video, "export").json()
    alive = ask(api, create(api, make_product())).json()
    old = datetime.now(UTC) - timedelta(minutes=11)
    update = text("UPDATE video_jobs SET status = :status, heartbeat_at = :at WHERE id = :id")
    db.execute(update, {"status": "running", "at": old, "id": lost["id"]})
    db.execute(update, {"status": "queued", "at": old, "id": forgotten["id"]})
    db.execute(update, {"status": "running", "at": datetime.now(UTC), "id": alive["id"]})
    db.commit()
    queue.clear()

    assert jobs.recover_jobs(db) == 1
    status = {item["id"]: item for item in api.get(JOBS).json()["items"]}
    assert status[lost["id"]]["status"] == "failed"
    assert "interrompida" in status[lost["id"]]["error_message"]
    assert status[alive["id"]]["status"] == "running"
    assert [str(job_id) for job_id in queue] == [forgotten["id"]]


def test_leftovers_of_a_crash_are_removed(db, video_dir, tmp_path, monkeypatch):
    monkeypatch.setattr(jobs.tempfile, "tempdir", str(tmp_path))
    old, recent = tmp_path / f"{jobs.WORK_PREFIX}a", tmp_path / f"{jobs.WORK_PREFIX}b"
    for folder in (old, recent):
        folder.mkdir()
        (folder / "cena1.mp4").write_bytes(b"x")
    partial, finished = video_dir / "a.part", video_dir / "a.mp4"
    for file in (partial, finished):
        file.write_bytes(b"x")
    for path in (old, partial, finished):
        os.utime(path, (1, 1))
    jobs.recover_jobs(db)
    assert [path.exists() for path in (old, recent, partial, finished)] == [
        False,
        True,
        False,
        True,
    ]


# --- legendas ---


def test_captions_are_split_and_timed(api, make_product, queue):
    caption = "Primeira frase da legenda, com tamanho razoável para ocupar as linhas. " * 4
    parts = split_caption(TEMPLATES["fullscreen"], caption, 10)
    assert len(parts) > 1
    assert " ".join(part.text for part in parts) == caption.strip()
    assert (parts[0].start, round(parts[-1].end, 6)) == (0, 10)
    assert all(a.end == b.start for a, b in zip(parts, parts[1:], strict=False))
    assert split_caption(TEMPLATES["card"], "", 5) == []

    scenes = [{"seconds": 2}, {"seconds": 3, "caption": "Olá, ação"}]
    video = saved(api, create(api, make_product()), scenes=scenes)
    job = ask(api, video).json()
    srt = api.get(f"{JOBS}/{job['id']}/subtitles")
    assert srt.content.decode() == "1\n00:00:02,000 --> 00:00:05,000\nOlá, ação\n"


def test_characters_without_drawing_are_dropped():
    assert (
        drawable_text("Fone 🎧 novo: ação & “aspas” – R$ 10") == "Fone novo: ação & “aspas” – R$ 10"
    )


# --- permissões ---


def test_visitors_and_other_origins_are_refused(api, new_client, make_product, queue):
    video = create(api, make_product())
    job = ask(api, video).json()
    stranger = new_client()
    for response in (
        stranger.get(URL),
        stranger.get(f"{URL}/{video['id']}"),
        ask(stranger, video, "export"),
        stranger.get(JOBS),
        stranger.get(f"{JOBS}/{job['id']}/file"),
        stranger.post(f"{JOBS}/{job['id']}/cancel"),
        stranger.delete(f"{URL}/{video['id']}"),
    ):
        assert response.status_code == 401
    evil = {"Origin": "http://evil.example"}
    assert api.post(f"{JOBS}/{job['id']}/cancel", headers=evil).status_code == 403
    assert api.get(f"{JOBS}/{job['id']}").json()["status"] == "queued"
