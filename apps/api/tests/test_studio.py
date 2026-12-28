"""Estúdio: estilos, escolha pelo tempo, versões, regras de honestidade e voz."""

import json
import uuid

import pytest
from sqlalchemy import text

from app.modules.content.brief import Brief
from app.modules.content.claims import IssueKind, find_issues
from app.modules.platforms.rules import Platform
from app.modules.studio.service import suggest_name
from app.modules.studio.styles import CTAS, STYLES, Story, write
from tests.conftest import run_alembic
from tests.samples import clip, photo
from tests.test_media import send_proof
from tests.test_video import URL, add_media, ask, create, make_content, save, saved

STUDIO = "/api/v1/studio/videos"
FEATURES = ["Bateria de 20 horas", "Cor preta", "Microfone embutido", "Estojo com carregador"]


def fake_brief(name="Fone Azul", price="R$ 129,90", features=FEATURES):
    return Brief(name, Platform.SHOPEE, "Áudio", price, tuple(features))


@pytest.fixture
def product(api, make_product):
    item = make_product(name="Fone Azul", price="129.90", features=FEATURES)
    for number, raw in enumerate((photo(), photo("red"), clip(seconds=4))):
        add_media(api, raw, title=f"Mídia {number}", product_ids=[item["id"]])
    return item


def studio(api, product, style="benefits", status=201, inputs=None, **values):
    payload = {
        "product_id": product["id"],
        "style": style,
        "inputs": {"name": "Fone Azul"} | (inputs or {}),
    } | values
    response = api.post(STUDIO, json=payload)
    assert response.status_code == status, response.text
    return response.json()


def detail(api, video):
    return api.get(f"{URL}/{video['id']}").json()


def analysis(api, product):
    response = api.get(f"/api/v1/products/{product['id']}/studio")
    assert response.status_code == 200, response.text
    return response.json()


# --- textos ---


@pytest.mark.parametrize("style", STYLES)
def test_no_style_claims_anything_beyond_the_facts(style):
    other = fake_brief("Fone Verde", "R$ 99,00", ["Cabo de 2 metros"])
    situation = "o fio sempre enrola na bolsa"
    story = Story(fake_brief(), "Fone Azul", situation, True, other, "Fone Verde")
    facts = f"{story.brief.facts}\n{story.other.facts}"
    seen = set()
    for index in range(len(CTAS)):
        beats = write(STYLES[style], story, index)
        seen.add(beats[0].text)
        texts = {str(n): f"{beat.text}\n{beat.caption}" for n, beat in enumerate(beats)}
        issues = [i for i in find_issues(texts, [], facts) if i.kind is not IssueKind.DISCLOSURE]
        assert issues == []
        for beat in beats:
            assert "{" not in f"{beat.text}{beat.caption}"
            assert len(beat.text) <= 120 and len(beat.caption) <= 400
            assert beat.text or beat.caption
    assert len(seen) == len(CTAS), "cada versão tem o seu gancho"


def test_unboxing_text_itself_says_it_is_a_simulation():
    assert all("simulação" in hook.lower() for hook in STYLES["unboxing"].hooks)


def test_suggested_name_never_cuts_a_word():
    assert suggest_name("Fone curto") == "Fone curto"
    name = "Fone De Ouvido Bluetooth Sem Fio Com Cancelamento De Ruído Preto Novo"
    long_name = suggest_name(name)
    assert len(long_name) <= 60 and long_name.endswith("Ruído")
    assert len(suggest_name("a" * 100)) == 60


# --- análise ---


def test_analysis_tells_what_exists_and_what_is_missing(api, make_product, product, voice):
    full = analysis(api, product)
    assert (full["features"], full["images"], full["clips"], full["missing"]) == (4, 2, 1, [])
    assert full["durations"] == [15, 30, 45, 60]
    reasons = {style["key"]: style["unavailable_reason"] for style in full["styles"]}
    assert reasons.pop("comparison") == "Cadastre outro produto para comparar."
    assert not any(reasons.values())
    off = {item["kind"] for item in full["capabilities"] if item["unavailable_reason"]}
    assert off == {"Imagem por IA", "Vídeo por IA", "Apresentador virtual"}

    empty = analysis(api, make_product(name="Vazio"))
    assert len(empty["missing"]) == 3
    reasons = {style["key"]: style["unavailable_reason"] for style in empty["styles"]}
    assert "2 característica" in reasons["benefits"]
    assert "característica" in reasons["demo"]
    assert reasons["offer"] is None

    voice.offline = True
    assert analysis(api, product)["voice"]["unavailable_reason"] == "Fora do ar."


# --- montagem ---


@pytest.mark.parametrize("target", [15, 30, 45, 60])
def test_duration_follows_the_voice_and_respects_the_target(api, product, voice, target):
    created = studio(api, product, target_seconds=target, voice="cadu", voice_speed=100)
    video = detail(api, created["videos"][0])
    spec = video["spec"]
    total = round(sum(scene["seconds"] for scene in spec["scenes"]), 1)
    assert created["seconds"] == [total]
    assert total <= target
    assert video["target_seconds"] == target
    for scene in spec["scenes"]:
        words = len((scene["caption"] or scene["text"]).split())
        assert scene["seconds"] == pytest.approx(max(words * 0.4 + 0.4, 1), abs=0.11)
    # Gancho no começo, chamada no fim e o aviso sempre presente.
    assert spec["scenes"][0]["text"] == "Fone Azul: o que você precisa saber"
    assert spec["scenes"][-1]["text"] == CTAS[0]
    assert spec["disclosure"] is True
    assert video["problems"] == video["issues"] == []


def test_longer_targets_say_more(api, product, voice):
    counts = []
    for target in (15, 30):
        [video] = studio(api, product, target_seconds=target, voice="cadu")["videos"]
        counts.append(len(detail(api, video)["spec"]["scenes"]))
    assert counts[0] < counts[1]


def test_scenes_vary(api, product, voice):
    [video] = studio(api, product, voice="cadu")["videos"]
    scenes = detail(api, video)["spec"]["scenes"]
    assert scenes[0]["transition"] == "cut"
    assert "cut" not in [scene["transition"] for scene in scenes[1:]]
    for before, after in zip(scenes, scenes[1:], strict=False):
        assert before["media_id"] != after["media_id"]
        assert before["move"] != after["move"]
        assert before["transition"] != after["transition"]


def test_versions_have_different_hooks_and_can_grow(api, product, voice):
    created = studio(api, product, versions=3, voice="cadu")["videos"]
    assert [video["version_label"] for video in created] == ["A", "B", "C"]
    videos = [detail(api, video) for video in created]
    hooks = {video["spec"]["scenes"][0]["text"] for video in videos}
    assert len(hooks) == 3
    assert [v["version_label"] for v in videos[0]["versions"]] == ["B", "C"]

    # Outra versão mantém o que foi editado e troca só o gancho.
    scenes = videos[0]["spec"]["scenes"]
    scenes[1]["text"] = "Texto meu"
    edited = saved(api, videos[0], scenes=scenes)
    response = api.post(f"{URL}/{edited['id']}/versions")
    assert response.status_code == 201, response.text
    fourth = response.json()
    assert fourth["version_label"] == "D"
    assert fourth["spec"]["scenes"][0]["text"] not in hooks
    assert fourth["spec"]["scenes"][1:] == edited["spec"]["scenes"][1:]


def test_version_of_a_video_made_outside_the_studio(api, make_product):
    product = make_product(features=FEATURES)
    video = create(api, product, content_id=make_content(api, product)["id"])
    assert (video["style"], video["version_label"], video["versions"]) == (None, None, [])
    other = api.post(f"{URL}/{video['id']}/versions").json()
    assert (other["version_label"], other["versions"][0]["version_label"]) == ("B", "A")
    assert other["spec"]["scenes"][0]["text"] != video["spec"]["scenes"][0]["text"]
    assert other["spec"]["scenes"][1:] == video["spec"]["scenes"][1:]


def test_version_limit(api, product):
    [video] = studio(api, product)["videos"]
    codes = [api.post(f"{URL}/{video['id']}/versions").status_code for _ in range(10)]
    assert codes == [201] * 9 + [409]


# --- regras de cada estilo ---


def test_situation_is_required_and_reviewed(api, product):
    assert "situação" in studio(api, product, "problem_solution", 422)["detail"][0]["msg"]
    inputs = {"situation": "testei todos e este é o melhor."}
    [video] = studio(api, product, "problem_solution", inputs=inputs)["videos"]
    video = detail(api, video)
    assert {issue["kind"] for issue in video["issues"]} == {"experience", "claim"}
    assert ask(api, video).status_code == 409


def test_comparison_uses_only_the_facts_of_both(api, make_product, product):
    studio(api, product, "comparison", 422)
    same = {"compare_product_id": product["id"]}
    studio(api, product, "comparison", 422, inputs=same)
    other = make_product(name="Fone Verde", price="99.00", features=["Cabo de 2 metros"])
    green = add_media(api, photo("green"), product_ids=[other["id"]])
    inputs = {"compare_product_id": other["id"], "compare_name": "Fone Verde"}
    video = detail(api, studio(api, product, "comparison", inputs=inputs)["videos"][0])
    texts = [scene["text"] for scene in video["spec"]["scenes"]]
    assert "Fone Azul: R$ 129,90" in texts and "Fone Verde: R$ 99,00" in texts
    [scene] = [s for s in video["spec"]["scenes"] if s["text"] == "Fone Verde: R$ 99,00"]
    assert scene["media_id"] == green["id"]
    assert video["issues"] == []
    # Se o preço do outro mudar, o vídeo passa a ter um número sem apoio.
    api.patch(f"/api/v1/products/{other['id']}", json={"price": "89.00"})
    assert [issue["excerpt"] for issue in detail(api, video)["issues"]] == ["99,00"]


def test_before_and_after_needs_proof_and_confirmation(api, make_product, product):
    before, after = add_media(api, photo("gray")), add_media(api, photo("white"))
    inputs = {"before_media_id": before["id"], "after_media_id": after["id"]}
    studio(api, product, "before_after", 422)
    studio(api, product, "before_after", 422, inputs=inputs)
    inputs["evidence_note"] = "Fotos feitas em casa em 10/12, com a mesma luz."
    studio(api, product, "before_after", 422, inputs=inputs)
    inputs["evidence_confirmed"] = True
    assert "comprovante" in str(studio(api, product, "before_after", 422, inputs=inputs))
    send_proof(api, before["id"])
    studio(api, product, "before_after", 422, inputs=inputs)
    send_proof(api, after["id"])
    video = detail(api, studio(api, product, "before_after", inputs=inputs)["videos"][0])
    scenes = {scene["text"]: scene["media_id"] for scene in video["spec"]["scenes"]}
    assert (scenes["Antes"], scenes["Depois"]) == (before["id"], after["id"])
    assert video["problems"] == []
    # Trocar o registro por outra foto tira o apoio do vídeo.
    swapped = [
        scene | ({"media_id": before["id"]} if scene["media_id"] == after["id"] else {})
        for scene in video["spec"]["scenes"]
    ]
    video = saved(api, video, scenes=swapped)
    assert "registro de depois" in video["problems"][0]
    assert ask(api, video).status_code == 409


def test_unboxing_keeps_the_simulation_notice(api, product):
    video = detail(api, studio(api, product, "unboxing")["videos"][0])
    assert video["spec"]["simulation"] is True
    refused = save(api, video, simulation=False)
    assert refused.status_code == 422
    assert "Simulação" in refused.text


def test_demo_uses_the_clip_and_moves_forward_in_it(api, make_product, product):
    bare = make_product(name="Sem clipe", features=FEATURES)
    studio(api, bare, "demo", 422)
    video = detail(api, studio(api, product, "demo")["videos"][0])
    [film] = [item["id"] for item in video["media"] if item["kind"] == "video"]
    starts = [s["clip_start"] for s in video["spec"]["scenes"] if s["media_id"] == film]
    assert len(starts) >= 3
    assert all(a != b for a, b in zip(starts, starts[1:], strict=False))
    assert video["problems"] == []


def test_unknown_options_are_refused(api, product):
    studio(api, product, "presenter", 422)
    studio(api, product, target_seconds=20, status=422)
    studio(api, product, voice="desconhecida", status=422)
    studio(api, product, versions=4, status=422)
    studio(api, {"id": str(uuid.uuid4())}, status=404)


# --- voz e edição ---


def test_saving_measures_the_voice_again(api, product, voice):
    video = detail(api, studio(api, product, voice="cadu", voice_speed=100)["videos"][0])
    scenes = video["spec"]["scenes"]
    scenes[1] |= {"text": "Curto", "caption": "Uma legenda com seis palavras aqui", "seconds": 20}
    video = saved(api, video, scenes=scenes)
    assert video["spec"]["scenes"][1]["seconds"] == 2.8
    assert "Uma legenda com seis palavras aqui" in voice.said
    # Salvar sem mudar nada não cria versão.
    assert saved(api, video)["revision"] == video["revision"]


def test_voice_offline_explains_and_keeps_the_video(api, product, voice):
    video = detail(api, studio(api, product, voice="cadu")["videos"][0])
    voice.offline = True
    refused = save(api, video, title="Outro título")
    assert refused.status_code == 422 and "desligue a voz" in refused.text
    studio(api, product, voice="cadu", status=422)
    assert saved(api, video, title="Outro título", voice=None)["title"] == "Outro título"


def test_voice_and_own_narration_do_not_mix(api, product, voice):
    video = detail(api, studio(api, product)["videos"][0])
    response = save(api, video, voice="cadu", narration_id=str(uuid.uuid4()))
    assert response.status_code == 422 and "não os dois" in response.text


def test_voice_sample_and_missing_service(api, voice):
    sample = api.get("/api/v1/voices/cadu/sample")
    assert sample.headers["content-type"] == "audio/wav"
    assert sample.content.startswith(b"RIFF")
    assert api.get("/api/v1/voices/outra/sample").status_code == 404
    voice.offline = True
    assert api.get("/api/v1/voices/cadu/sample").status_code == 502


def test_without_the_service_only_the_voice_stops(api, product):
    # Sem a voz de mentira: nos testes o endereço do serviço está vazio.
    status = api.get("/api/v1/voices").json()
    assert "não está instalado" in status["unavailable_reason"]
    assert studio(api, product)["seconds"][0] <= 30


def test_routes_require_login(client):
    some = uuid.uuid4()
    assert client.get(f"/api/v1/products/{some}/studio").status_code == 401
    assert client.post(STUDIO, json={}).status_code == 401
    assert client.post(f"{URL}/{some}/versions").status_code == 401
    assert client.get("/api/v1/voices/cadu/sample").status_code == 401


# --- migração ---


def test_older_version_can_read_the_videos_after_going_back(api, product, voice, owner_engine):
    old = create(api, product)
    new = detail(api, studio(api, product, voice="cadu")["videos"][0])

    def specs():
        with owner_engine.connect() as connection:
            rows = connection.execute(text("SELECT id::text, spec FROM videos")).all()
        return dict(tuple(row) for row in rows)

    try:
        result = run_alembic("downgrade", "0008")
        assert result.returncode == 0, result.stderr
        found = specs()
        for video in (old, new):
            spec = found[video["id"]]
            assert set(spec) == {
                "template", "disclosure", "scenes", "narration_id", "narration_volume",
                "soundtrack_id", "soundtrack_volume",
            }  # fmt: skip
            assert spec["template"] == "fullscreen"
            for before, after in zip(video["spec"]["scenes"], spec["scenes"], strict=True):
                assert before["text"] == after["text"]
            assert not {"move", "transition"} & set(json.dumps(spec["scenes"]).split('"'))
    finally:
        assert run_alembic("upgrade", "head").returncode == 0
    assert detail(api, new)["spec"]["voice"] is None


def test_estimate_is_close_to_what_is_built(api, product):
    styles = {style["key"]: style for style in analysis(api, product)["styles"]}
    for target in (15, 30, 60):
        expected = styles["benefits"]["silent_estimates"][str(target)]
        assert expected <= target
        built = studio(api, product, target_seconds=target)["seconds"][0]
        assert abs(built - expected) <= 1
    assert styles["benefits"]["silent_estimates"]["60"] < 60
    assert styles["benefits"]["estimates"]["60"] < 60
