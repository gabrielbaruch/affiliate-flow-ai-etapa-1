"""Renderização real: API, fila, worker, FFmpeg e arquivo final.

O arquivo é conferido com o PyAV, que traz as próprias bibliotecas de vídeo e não
participa da geração. Toda a mídia vem de tests/samples.py.
"""

import dataclasses
import hashlib
import itertools
import threading
import time
import uuid
from io import BytesIO

import av
import numpy
import pytest
from celery.contrib.testing.worker import start_worker
from sqlalchemy import text

from app.core import ffmpeg
from app.modules.video import jobs, renderer
from app.modules.video.templates import TEMPLATES
from app.worker.celery_app import celery_app
from tests.samples import clip, photo, tone
from tests.test_media import send_proof
from tests.test_video import JOBS, add_media, ask, create, saved


@pytest.fixture
def worker():
    with start_worker(celery_app, perform_ping_check=False, pool="solo", loglevel="WARNING"):
        yield


def wait(api, job, seconds=90):
    deadline = time.monotonic() + seconds
    seen = [job["progress"]]
    while job["status"] in ("queued", "running"):
        assert time.monotonic() < deadline, job
        time.sleep(0.2)
        job = api.get(f"{JOBS}/{job['id']}").json()
        seen.append(job["progress"])
    assert seen == sorted(seen)
    return job


def run(api, video, db, kind="preview"):
    """Executa sem worker, para os casos que não dependem da fila."""
    job = ask(api, video, kind)
    assert job.status_code == 202, job.text
    jobs.run_job(db, uuid.UUID(job.json()["id"]))
    return api.get(f"{JOBS}/{job.json()['id']}").json()


def download(api, job):
    response = api.get(f"{JOBS}/{job['id']}/file")
    assert response.status_code == 200
    return response.content


def frames(raw):
    with av.open(BytesIO(raw)) as container:
        return [(frame.pts, frame) for frame in container.decode(video=0)]


def sound(raw):
    with av.open(BytesIO(raw)) as container:
        return numpy.concatenate(
            [frame.to_ndarray().mean(axis=0) for frame in container.decode(audio=0)]
        )


def strength(samples, hertz, start, end, rate=48_000):
    """Amplitude de um tom em um trecho, para saber qual áudio está tocando."""
    part = samples[int(start * rate) : int(end * rate)]
    times = numpy.arange(len(part)) / rate
    return 2 * abs(numpy.mean(part * numpy.exp(-2j * numpy.pi * hertz * times)))


def color(frame, x, y):
    return tuple(int(value) for value in frame.to_ndarray(format="rgb24")[y, x])


def near(actual, expected, tolerance=14):
    return all(abs(a - b) <= tolerance for a, b in zip(actual, expected, strict=True))


def test_full_production_through_the_queue(api, make_product, worker):
    product = make_product(name="Fone de teste", features=["Cor verde", "Cabo de 1 metro"])
    picture = add_media(api, photo("#0b6352"), title="Foto própria", product_ids=[product["id"]])
    film = add_media(api, clip(seconds=3, size="640x360", hertz=1000), title="Clipe próprio")
    voice = add_media(api, tone("mp3", seconds=3, hertz=440, volume=4), title="Narração própria")
    music = add_media(
        api,
        tone("m4a", seconds=2, hertz=3000, volume=6),
        title="Trilha de teste",
        origin="stock_library",
        license="cc_by",
        attribution="Trilha: Ana Teste, CC BY 4.0",
    )
    send_proof(api, music["id"])
    scenes = [
        {"media_id": picture["id"], "seconds": 3, "text": "Fone de teste", "caption": "Cor verde"},
        {"media_id": film["id"], "seconds": 2, "clip_volume": 100, "caption": "Cabo de 1 metro"},
        {"seconds": 1.5, "text": "Veja no link"},
    ]
    video = saved(
        api,
        create(api, product),
        scenes=scenes,
        narration_id=voice["id"],
        soundtrack_id=music["id"],
        soundtrack_volume=50,
    )
    preview, export = ask(api, video), ask(api, video, "export")
    assert (preview.status_code, export.status_code) == (202, 202)
    preview, export = wait(api, preview.json()), wait(api, export.json())

    for job, size in ((preview, (540, 960)), (export, (1080, 1920))):
        assert (job["status"], job["progress"]) == ("succeeded", 100), job
        assert (job["width"], job["height"]) == size
        assert (job["duration_ms"], job["has_sound"]) == (6500, True)
        raw = download(api, job)
        assert (len(raw), hashlib.sha256(raw).hexdigest()) == (job["size_bytes"], job["sha256"])
        # Índice antes dos dados: o vídeo começa a tocar antes de baixar inteiro.
        assert raw.index(b"moov") < raw.index(b"mdat")

        with av.open(BytesIO(raw)) as container:
            assert [stream.type for stream in container.streams] == ["video", "audio"]
            picture_track, sound_track = container.streams
            context = picture_track.codec_context
            assert (context.name, context.pix_fmt) == ("h264", "yuv420p")
            assert (context.width, context.height) == size
            assert picture_track.average_rate == 30
            assert (sound_track.codec_context.name, sound_track.codec_context.rate) == (
                "aac",
                48000,
            )
            assert abs(container.duration / 1_000_000 - 6.5) < 0.05

        # Decodifica tudo: nenhum quadro perdido nem intervalo irregular nas emendas.
        decoded = frames(raw)
        assert len(decoded) == 195
        assert len({b - a for (a, _), (b, _) in zip(decoded, decoded[1:], strict=False)}) == 1

        # Imagens certas nas horas certas.
        x, y = size[0] // 2, size[1] // 2
        edge = size[1] * 9 // 10
        assert near(color(decoded[45][1], x, y), (242, 182, 50))
        assert near(color(decoded[45][1], 10, edge), (11, 99, 82))
        assert near(color(decoded[120][1], x, y), (254, 0, 0))
        assert near(color(decoded[185][1], 10, edge), (20, 25, 28))

        # Áudios certos nas horas certas: narração até 3 s, som do clipe de 3 a 5 s, trilha sempre.
        samples = sound(raw)
        assert abs(len(samples) / 48_000 - 6.5) < 0.05
        assert strength(samples, 440, 0.5, 2.5) > 0.2
        assert strength(samples, 440, 3.5, 4.5) < 0.01
        assert strength(samples, 1000, 3.3, 4.7) > 0.05
        assert strength(samples, 1000, 0.5, 2.5) < 0.01
        quiet, loud = strength(samples, 3000, 0.5, 2.5), strength(samples, 3000, 4, 4.8)
        assert 0 < quiet < loud / 2, "a trilha abaixa durante a narração"

    credits = [item["attribution"] for item in export["media"] if item["attribution"]]
    assert credits == ["Trilha: Ana Teste, CC BY 4.0"]
    named = api.get(f"{JOBS}/{export['id']}/file?download=true").headers["content-disposition"]
    assert named == f'attachment; filename="fone-de-teste-v{video["revision"]}.mp4"'
    part = api.get(f"{JOBS}/{export['id']}/file", headers={"Range": "bytes=0-99"})
    assert (part.status_code, len(part.content)) == (206, 100)


@pytest.mark.parametrize("template", TEMPLATES)
def test_every_template_renders_text_caption_and_whole_media(api, make_product, db, template):
    product = make_product()
    wide = add_media(api, clip(seconds=1, size="640x200"))
    logo = add_media(api, photo("#a92b20", image_format="PNG"))
    base = {"media_id": logo["id"], "seconds": 1, "fit": "contain"}
    scenes = [base, base | {"text": "Texto “grande” 100%"}, base | {"caption": "Legenda: 'ok'"}]
    # Clipe de 1 s em uma cena de 2 s: o último quadro fica parado.
    scenes.append({"media_id": wide["id"], "seconds": 2, "fit": "contain"})
    scenes_text = [scene | {"motion": False} for scene in scenes]
    video = saved(
        api, create(api, product), scenes=scenes_text, template=template, claims_confirmed=True
    )
    job = run(api, video, db)
    assert job["status"] == "succeeded", job
    assert job["has_sound"] is False
    raw = download(api, job)
    decoded = [frame for _, frame in frames(raw)]
    assert len(decoded) == 150
    assert numpy.abs(sound(raw)).max() < 0.001

    def region(frame, box):
        x, y, width, height = (side // 2 for side in box)
        return frame.to_ndarray(format="rgb24")[y : y + height, x : x + width].astype(int)

    def difference(first, second, box):
        return numpy.abs(region(decoded[first], box) - region(decoded[second], box)).max()

    design = TEMPLATES[template]
    assert difference(15, 45, design.text) > 100, "o texto aparece"
    assert difference(15, 75, design.caption) > 100, "a legenda aparece"
    x, y, width, height = design.frame
    center = ((x + width // 2) // 2, (y + height // 2) // 2)
    assert near(color(decoded[140], *center), (254, 0, 0)), "o clipe curto fica no último quadro"


def test_new_preview_replaces_the_old_file_and_exports_stay(api, make_product, db, video_dir):
    video = saved(api, create(api, make_product()), scenes=[{"text": "Olá", "seconds": 1}])
    first, export = run(api, video, db), run(api, video, db, "export")
    second = run(api, video, db)
    available = {job["id"]: job["file_available"] for job in api.get(JOBS).json()["items"]}
    assert available == {first["id"]: False, export["id"]: True, second["id"]: True}
    assert len(list(video_dir.iterdir())) == 2

    assert api.delete(f"{JOBS}/{export['id']}/file").status_code == 204
    assert api.get(f"{JOBS}/{export['id']}/file").status_code == 404
    after = api.get(f"{JOBS}/{export['id']}").json()
    assert (after["status"], after["file_available"]) == ("succeeded", False)
    # Arquivo sumido do disco: a tarefa diz a verdade e não quebra.
    jobs.job_path(uuid.UUID(second["id"])).unlink()
    assert api.get(f"{JOBS}/{second['id']}").json()["file_available"] is False


def test_failures_are_recorded_and_leave_no_file(api, make_product, db, video_dir):
    film = add_media(api, clip(seconds=2))
    video = saved(api, create(api, make_product()), scenes=[{}, {"media_id": film["id"]}])
    # Estraga o arquivo guardado depois de validado.
    db.execute(text("UPDATE media_assets SET content = substring(content for 600)"))
    db.commit()
    job = run(api, video, db)
    assert job["status"] == "failed"
    assert job["error_message"] == "Cena 2: não foi possível montar a imagem."
    assert job["error_detail"] and "/tmp" not in job["error_detail"]
    assert job["finished_at"] and not job["file_available"]
    assert list(video_dir.iterdir()) == []
    assert api.get(JOBS, params={"status": "failed"}).json()["total"] == 1


def test_license_lost_while_waiting_in_the_queue(api, make_product, db, monkeypatch):
    image = add_media(api, photo())
    video = saved(api, create(api, make_product()), scenes=[{"media_id": image["id"]}])
    monkeypatch.setattr(jobs, "_dispatch", lambda _: None)
    job = ask(api, video).json()
    api.delete(f"/api/v1/media/{image['id']}")
    jobs.run_job(db, uuid.UUID(job["id"]))
    job = api.get(f"{JOBS}/{job['id']}").json()
    assert job["status"] == "failed"
    assert "excluída" in job["error_message"]


def test_unexpected_errors_and_full_disk_are_recorded(api, make_product, db, monkeypatch):
    video = saved(api, create(api, make_product()), scenes=[{"seconds": 1}])

    def fail_with(error):
        def broken(*_, **__):
            raise error

        monkeypatch.setattr(jobs, "render", broken)
        return run(api, video, db)

    unexpected = fail_with(ValueError("dado interno"))
    assert unexpected["status"] == "failed"
    assert unexpected["error_detail"] == "ValueError"
    assert "espaço em disco" in fail_with(OSError(28, "No space left on device"))["error_message"]


def test_cancel_stops_ffmpeg(api, make_product, worker, video_dir):
    scenes = [{"seconds": 30, "text": f"Cena {n}"} for n in range(1, 7)]
    video = saved(api, create(api, make_product()), scenes=scenes, claims_confirmed=True)
    job = ask(api, video, "export").json()
    while api.get(f"{JOBS}/{job['id']}").json()["progress"] == 0:
        time.sleep(0.1)
    assert api.post(f"{JOBS}/{job['id']}/cancel").json()["status"] == "canceled"
    # O worker volta a atender logo, em vez de terminar os três minutos de vídeo.
    small = saved(api, create(api, make_product()), scenes=[{"seconds": 1}])
    assert wait(api, ask(api, small).json(), seconds=20)["status"] == "succeeded"
    assert api.get(f"{JOBS}/{job['id']}").json()["status"] == "canceled"
    assert len(list(video_dir.iterdir())) == 1


def test_ffmpeg_timeout_kills_the_process():
    started = time.monotonic()
    with pytest.raises(ffmpeg.FfmpegError) as error:
        ffmpeg.run(["-re", "-f", "lavfi", "-i", "anullsrc", "-f", "null", "-"], timeout=1)
    assert error.value.timed_out
    assert time.monotonic() - started < 5


def test_playlist_disguised_as_video_cannot_open_other_files(tmp_path):
    secret = tmp_path / "segredo.wav"
    secret.write_bytes(tone())
    playlist = tmp_path / "falso.mp4"
    playlist.write_text(f"#EXTM3U\n#EXTINF:1,\n{secret}\n")
    with pytest.raises(ffmpeg.FfmpegError):
        ffmpeg.stream_duration_ms(playlist, "video/mp4", "a")


def moving_input(tmp_path, scenes=4):
    path = tmp_path / "foto"
    path.write_bytes(photo())
    source = renderer.Source(path, "image", "image/jpeg")
    transitions = ("cut", "slide_left", "cut", "zoom")
    return renderer.RenderInput(
        template=next(iter(TEMPLATES.values())),
        dynamic=True,
        caption_words=True,
        effects=True,
        scenes=[
            renderer.SceneInput(
                frames=40, source=source, text=f"Cena {n}", caption="Bateria de 20 horas",
                transition=transitions[n],
            )
            for n in range(scenes)
        ],
    )  # fmt: skip


def test_scenes_side_by_side_give_the_same_video(tmp_path):
    data, videos = moving_input(tmp_path), []
    for parallel in (1, 3):
        folder = tmp_path / str(parallel)
        folder.mkdir()
        seen = []
        path, result = renderer.render(
            data, renderer.PROFILES["preview"], folder, seen.append, parallel
        )
        assert result.duration_ms == 160 * 1000 // 30
        assert seen == sorted(seen)
        videos.append(frames(path.read_bytes()))
    first, second = videos
    assert [pts for pts, _ in first] == [pts for pts, _ in second]
    assert len(first) == 160
    steps = {b - a for a, b in itertools.pairwise(pts for pts, _ in first)}
    assert len(steps) == 1
    for (_, one), (_, other) in zip(first, second, strict=True):
        difference = one.to_ndarray(format="gray").astype(int) - other.to_ndarray(format="gray")
        assert abs(difference).mean() < 1


@pytest.mark.parametrize("parallel", [1, 3])
def test_stopping_ends_every_scene(tmp_path, parallel):
    class Stopped(Exception):
        pass

    def stop(percent):
        if percent:
            raise Stopped

    data = dataclasses.replace(moving_input(tmp_path), scenes=[
        dataclasses.replace(scene, frames=600) for scene in moving_input(tmp_path).scenes
    ])  # fmt: skip
    start = time.monotonic()
    with pytest.raises(Stopped):
        renderer.render(data, renderer.PROFILES["export"], tmp_path, stop, parallel)
    assert time.monotonic() - start < 30
    assert not [t for t in threading.enumerate() if t.name.startswith("ThreadPoolExecutor")]


def test_a_broken_scene_names_itself(tmp_path):
    data = moving_input(tmp_path)
    broken = tmp_path / "quebrada"
    broken.write_bytes(b"nada")
    scenes = list(data.scenes)
    scenes[2] = dataclasses.replace(
        scenes[2], source=renderer.Source(broken, "image", "image/jpeg")
    )
    with pytest.raises(renderer.RenderError, match="Cena 3"):
        renderer.render(
            dataclasses.replace(data, scenes=scenes),
            renderer.PROFILES["preview"],
            tmp_path,
            lambda _: None,
            3,
        )
