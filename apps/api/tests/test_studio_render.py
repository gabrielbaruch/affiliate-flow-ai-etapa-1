"""Renderização das opções do estúdio: voz, legendas no tempo, movimento, passagens e avisos."""

import re

import numpy
import pytest

from app.modules.studio.styles import STYLES
from app.modules.video.overlays import BOLD, _font, _wrap, spoken_caption
from app.modules.video.renderer import MOVES, TRANSITIONS
from app.modules.video.speech import LEAD
from app.modules.video.templates import TEMPLATES
from tests.samples import clip, photo, tone
from tests.test_studio import detail, product, studio  # noqa: F401
from tests.test_video import JOBS, add_media, create, saved
from tests.test_video_render import color, download, frames, near, run, sound, strength


def srt(api, job):
    raw = api.get(f"{JOBS}/{job['id']}/subtitles").text
    found = re.findall(r"\d+\n(\S+) --> (\S+)\n(.+)\n", raw)

    def seconds(stamp):
        hours, minutes, rest = stamp.split(":")
        return int(hours) * 3600 + int(minutes) * 60 + float(rest.replace(",", "."))

    return [(text, seconds(start), seconds(end)) for start, end, text in found]


def difference(a, b):
    first, second = (frame.to_ndarray(format="rgb24").astype(int) for frame in (a, b))
    return numpy.abs(first - second).mean()


def test_studio_video_with_voice(api, product, voice, db):  # noqa: F811
    video = detail(api, studio(api, product, target_seconds=15, voice="cadu")["videos"][0])
    job = run(api, video, db)
    assert job["status"] == "succeeded", job
    scenes = video["spec"]["scenes"]
    assert job["duration_ms"] == pytest.approx(sum(s["seconds"] for s in scenes) * 1000, abs=40)
    raw = download(api, job)
    decoded = [frame for _, frame in frames(raw)]
    assert len(decoded) == round(job["duration_ms"] * 30 / 1000)

    # A voz toca dentro da cena e cala no respiro entre uma e outra.
    samples, start = sound(raw), 0
    for scene in scenes:
        end = start + scene["seconds"]
        assert strength(samples, 440, start + 0.3, end - 0.5) > 0.05
        start = end

    # As legendas do SRT ficam em ordem, sem sobrepor, e trazem tudo o que foi dito.
    captions = srt(api, job)
    said = " ".join(scene["caption"] or scene["text"] for scene in scenes)
    assert " ".join(text for text, _, _ in captions) == said
    times = [time for _, start, end in captions for time in (start, end)]
    assert times == sorted(times)
    assert captions[0][1] == pytest.approx(LEAD, abs=0.002)


def test_words_light_up_when_spoken(api, make_product, voice, db):
    item = make_product()
    scenes = [{"caption": "Primeira segunda terceira", "seconds": 1}]
    video = saved(
        api, create(api, item), scenes=scenes, voice="cadu", caption_style="words",
        pace="dynamic", claims_confirmed=True,
    )  # fmt: skip
    job = run(api, video, db)
    decoded = [frame for _, frame in frames(download(api, job))]

    def yellow_center(moment):
        pixels = decoded[round(moment * 30)].to_ndarray(format="rgb24").astype(int)
        mask = (pixels[..., 0] > 200) & (pixels[..., 1] > 160) & (pixels[..., 2] < 90)
        rows, columns = mask.nonzero()
        return (rows.mean(), columns.mean()) if len(rows) else None

    assert yellow_center(0.05) is None
    centers = [yellow_center(LEAD + 0.4 * n + 0.2) for n in range(3)]
    assert None not in centers
    assert len({(round(y), round(x)) for y, x in centers}) == 3


def test_spoken_caption_follows_each_word():
    text = "Uma frase. Outra frase um pouco mais longa do que a primeira"
    words = [(n * 0.5, n * 0.5 + 0.4) for n in range(len(text.split()))]
    for short in (True, False):
        parts = spoken_caption(TEMPLATES["fullscreen"], text, words, short=short)
        assert " ".join(part.text for part in parts) == text
        assert [time for part in parts for time in part.words] == words
        for part, following in zip(parts, parts[1:], strict=False):
            assert part.end == following.start


@pytest.mark.parametrize("move", MOVES)
def test_every_move_changes_the_picture(api, make_product, db, move):
    item = make_product()
    picture = add_media(api, photo(size=(1080, 1920)))
    scene = {"media_id": picture["id"], "seconds": 1, "move": move}
    video = saved(api, create(api, item), scenes=[scene])
    decoded = [frame for _, frame in frames(download(api, run(api, video, db)))]
    assert len(decoded) == 30
    assert difference(decoded[0], decoded[-1]) > 0.3


def test_dynamic_pace_cuts_inside_the_scene(api, make_product, db):
    item = make_product()
    picture = add_media(api, photo(size=(1080, 1920)))
    scenes = [{"media_id": picture["id"], "seconds": 4.4}]
    video = saved(api, create(api, item), scenes=scenes, pace="dynamic")
    decoded = [frame for _, frame in frames(download(api, run(api, video, db)))]
    assert len(decoded) == 132
    jumps = [difference(a, b) for a, b in zip(decoded, decoded[1:], strict=False)]
    assert jumps.index(max(jumps)) == 65
    assert max(jumps) > 5 * sorted(jumps)[len(jumps) // 2]


@pytest.mark.parametrize("transition", TRANSITIONS)
def test_transitions_keep_time_and_mix_the_scenes(api, make_product, db, transition):
    item = make_product()
    ids = [add_media(api, photo(name, (1080, 1920)))["id"] for name in ("red", "blue")]
    scenes = [{"media_id": key, "seconds": 1, "motion": False} for key in ids]
    scenes[1]["transition"] = transition
    video = saved(api, create(api, item), scenes=scenes, effects=True)
    job = run(api, video, db)
    assert (job["status"], job["has_sound"], job["duration_ms"]) == ("succeeded", True, 2000), job
    raw = download(api, job)
    decoded = [frame for _, frame in frames(raw)]
    assert len(decoded) == 60
    assert near(color(decoded[28], 20, 900), (254, 0, 0))
    assert near(color(decoded[45], 20, 900), (0, 0, 254))
    middle = decoded[33]
    assert difference(middle, decoded[28]) > 3 and difference(middle, decoded[45]) > 3
    # O efeito de passagem soa na troca e só nela.
    samples = numpy.abs(sound(raw))
    assert samples[int(0.95 * 48_000) : int(1.3 * 48_000)].max() > 0.02
    assert samples[: int(0.8 * 48_000)].max() < 0.002


def test_both_notices_stay_on_screen(api, make_product, db):
    item = make_product()
    video = saved(api, create(api, item), scenes=[{"seconds": 1}], simulation=True)
    plain = saved(api, create(api, item), scenes=[{"seconds": 1}])
    with_notice, without = (
        [frame for _, frame in frames(download(api, run(api, v, db)))] for v in (video, plain)
    )
    area = (slice(80, 108), slice(170, 280))
    for frame, other in ((with_notice[0], without[0]), (with_notice[-1], without[-1])):
        shown, empty = (f.to_ndarray(format="rgb24")[area] for f in (frame, other))
        assert shown.max() > 200 > empty.max()


def test_notice_stays_during_the_transition(api, make_product, db):
    scenes = [{"seconds": 1}, {"seconds": 1, "transition": "slide_up"}]
    video = saved(api, create(api, make_product()), scenes=scenes)
    decoded = [frame for _, frame in frames(download(api, run(api, video, db)))]
    area = (slice(80, 108), slice(40, 160))
    for frame in decoded[28:42]:
        assert frame.to_ndarray(format="rgb24")[area].max() > 200


def test_price_is_never_split_between_lines():
    assert _wrap("Fone Azul: R$ 129,90", _font(BOLD, 92), 600)[-1] == "R$ 129,90"


def test_smaller_resolution(api, make_product, db):
    video = saved(api, create(api, make_product()), scenes=[{"seconds": 1}], resolution=720)
    job = run(api, video, db, "export")
    assert (job["status"], job["width"], job["height"]) == ("succeeded", 720, 1280), job


def test_voice_over_soundtrack_and_missing_letters(api, make_product, voice, db):
    item = make_product()
    music = add_media(api, tone("m4a", seconds=2, hertz=3000, volume=6), title="Trilha própria")
    film = add_media(api, clip(seconds=2, size="640x360"))
    scenes = [
        {"media_id": film["id"], "text": "Ελληνικά и ação", "caption": "Uma fala de teste"},
        {"seconds": 3, "transition": "zoom"},
    ]
    video = saved(
        api, create(api, item), scenes=scenes, voice="jeff", template="impact",
        caption_style="words", pace="dynamic", soundtrack_id=music["id"], soundtrack_volume=50,
    )  # fmt: skip
    job = run(api, video, db)
    assert job["status"] == "succeeded", job
    samples = sound(download(api, job))
    quiet, loud = strength(samples, 3000, 0.6, 1.6), strength(samples, 3000, 2.9, 3.6)
    assert 0 < quiet < loud / 2


def test_longer_speech_is_never_cut(api, product, voice, db):  # noqa: F811
    video = detail(api, studio(api, product, target_seconds=15, voice="cadu")["videos"][0])
    planned = sum(scene["seconds"] for scene in video["spec"]["scenes"])
    voice.extra = 0.5
    job = run(api, video, db)
    assert job["status"] == "succeeded", job
    assert job["duration_ms"] / 1000 > planned + 1


def test_voice_failure_is_explained(api, product, voice, db):  # noqa: F811
    video = detail(api, studio(api, product, voice="cadu")["videos"][0])
    voice.offline = True
    job = run(api, video, db)
    assert (job["status"], job["error_message"]) == (
        "failed",
        "O serviço de voz está fora do ar.",
    )


@pytest.mark.parametrize("template", sorted({style.template for style in STYLES.values()}))
def test_studio_templates_render_without_voice(api, product, db, template):  # noqa: F811
    video = detail(
        api, studio(api, product, target_seconds=15, template=template, style="offer")["videos"][0]
    )
    job = run(api, video, db)
    assert job["status"] == "succeeded", job
    assert srt(api, job)
