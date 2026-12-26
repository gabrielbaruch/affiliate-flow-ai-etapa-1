import uuid
from concurrent.futures import ThreadPoolExecutor

import pytest

from app.core.errors import ProviderError
from app.modules.content.brief import Brief
from app.modules.content.claims import find_issues
from app.modules.content.providers import registry
from app.modules.content.providers.base import GenerationRequest, ModelInfo, Tone
from app.modules.content.providers.templates import MODELS, TemplateProvider
from app.modules.content.schemas import ContentFields
from app.modules.platforms.rules import Platform

URL = "/api/v1/contents"
FEATURES = ["Bateria de 20 horas", "Cor preta", "Bluetooth 5.3"]
MANUAL = {
    "title": "Roteiro do fone",
    "hook": "Conheça este fone",
    "script": "Mostre o produto.",
    "cta": "Veja no link",
    "caption": "Fone preto. Contém link de afiliado.",
    "hashtags": ["#publi", "fone"],
}


def drafts(api, product, **overrides):
    payload = {"model": "presentation"} | overrides
    return api.post(f"/api/v1/products/{product['id']}/content-drafts", json=payload)


def create(api, product, **overrides):
    response = api.post(URL, json=MANUAL | {"product_id": product["id"]} | overrides)
    assert response.status_code == 201, response.text
    return response.json()


def save(api, content, base_version=None, **overrides):
    current = {key: content["current"][key] for key in MANUAL}
    payload = current | {"base_version": base_version or content["current_version"]} | overrides
    return api.post(f"{URL}/{content['id']}/versions", json=payload)


# --- modelos locais ---


@pytest.mark.parametrize("tone", list(Tone))
@pytest.mark.parametrize("model", list(MODELS))
@pytest.mark.parametrize("platform", list(Platform))
def test_every_template_text_uses_only_known_facts(model, tone, platform):
    brief = Brief("Fone {name} 100%", platform, "Áudio", "R$ 1.234,56", tuple(FEATURES))
    request = GenerationRequest(model, tone, include_price=True, count=420, offset=0)
    generated = TemplateProvider().generate(brief, request)
    texts = set()
    for draft in generated:
        assert find_issues(draft.texts, draft.hashtags, brief.facts) == []
        assert brief.name in draft.hook and draft.hook in draft.script and draft.cta
        assert "link de afiliado" in draft.caption
        assert "#publi" in draft.hashtags
        assert "R$ 1.234,56" in draft.caption
        assert not {"{at_platform}", "None"} & set(draft.caption.split())
        texts.add((draft.hook, draft.cta, draft.caption))
    assert len(texts) == 420


def test_longest_valid_product_still_fits(api, make_product):
    product = make_product(name="N" * 200, features=[f"{i:02d}" + "x" * 198 for i in range(20)])
    for model in MODELS:
        response = drafts(api, product, model=model, include_price=True, count=5)
        assert response.status_code == 200, response.text
        assert len(response.json()) == 5


def test_generation_uses_product_data_and_stores_nothing(api, make_product):
    category = api.post("/api/v1/categories", json={"name": "Áudio e Vídeo"}).json()
    product = make_product(
        name="Fone Azul",
        features=FEATURES,
        category_id=category["id"],
        notes="margem secreta",
        commission_percent="7.77",
    )
    response = drafts(api, product, include_price=True)
    assert response.status_code == 200
    assert len(response.json()) == 3
    first = response.json()[0]
    assert "Bateria de 20 horas; Cor preta; Bluetooth 5.3." in first["script"]
    assert "Categoria: Áudio e Vídeo." in first["script"]
    assert "R$ 100,00" in first["caption"]
    assert first["hashtags"] == [
        "#publi",
        "#linkdeafiliado",
        "#shopee",
        "#audioevideo",
        "#fone",
        "#azul",
    ]
    assert "secreta" not in response.text and "7,77" not in response.text
    assert "100,00" not in drafts(api, product, include_price=False).text
    assert api.get(URL).json()["total"] == 0


def test_offset_brings_different_variations(api, make_product):
    product = make_product()
    first = {d["hook"] for d in drafts(api, product, count=3).json()}
    second = {d["hook"] for d in drafts(api, product, count=3, offset=3).json()}
    assert len(first) == len(second) == 3
    assert not first & second
    assert drafts(api, product).json() == drafts(api, product).json()


def test_models_that_need_features_say_so(api, make_product):
    product = make_product()
    options = api.get(f"/api/v1/products/{product['id']}/content-options").json()
    assert [provider["key"] for provider in options] == ["templates"]
    reasons = {m["key"]: m["unavailable_reason"] for m in options[0]["models"]}
    assert reasons["presentation"] is None
    assert "2" in reasons["features"]
    assert drafts(api, product, model="features").status_code == 422
    assert "página do anúncio" in drafts(api, product).json()[0]["script"]


@pytest.mark.parametrize(
    "payload",
    [{"model": "nao_existe"}, {"provider": "openai"}, {"count": 6}, {"count": 0}, {"tone": "x"}],
)
def test_invalid_generation_requests(api, make_product, payload):
    assert drafts(api, make_product(), **payload).status_code == 422


# --- provedor substituível ---


class FakeProvider:
    key = "fake"
    label = "IA de teste"

    def __init__(self, answer):
        self.answer = answer
        self.brief = None

    def models(self, brief):
        return [ModelInfo("m1", "Modelo 1", "Teste")]

    def generate(self, brief, request):
        self.brief = brief
        if isinstance(self.answer, Exception):
            raise self.answer
        return [ContentFields.model_validate(item) for item in self.answer]


@pytest.fixture
def fake_provider(monkeypatch):
    monkeypatch.setattr(registry, "_providers", dict(registry._providers))

    def _install(answer):
        provider = FakeProvider(answer)
        registry.register(provider)
        return provider

    return _install


def test_new_provider_plugs_in_without_other_changes(api, make_product, fake_provider):
    provider = fake_provider([MANUAL])
    product = make_product(notes="margem secreta")
    options = api.get(f"/api/v1/products/{product['id']}/content-options").json()
    assert [item["key"] for item in options] == ["templates", "fake"]
    draft = drafts(api, product, provider="fake", model="m1").json()[0]
    assert "secreta" not in repr(provider.brief) and "10.00" not in repr(provider.brief)
    saved = create(api, product, **draft, provider="fake", model="m1")
    assert saved["current"]["origin"] == "generated"
    assert (saved["current"]["provider"], saved["current"]["model"]) == ("fake", "m1")


def test_provider_output_with_invented_claims_is_discarded(api, make_product, fake_provider):
    invented = MANUAL | {"hook": "Testei e é o melhor fone"}
    product = make_product()
    fake_provider([invented, MANUAL])
    kept = drafts(api, product, provider="fake", model="m1").json()
    assert [draft["hook"] for draft in kept] == [MANUAL["hook"]]
    fake_provider([invented])
    assert drafts(api, product, provider="fake", model="m1").status_code == 502


@pytest.mark.parametrize("answer", [ProviderError("Fora do ar."), [{"title": "x" * 999}], []])
def test_provider_failure_is_reported(api, make_product, fake_provider, answer):
    fake_provider(answer)
    response = drafts(api, make_product(), provider="fake", model="m1")
    assert response.status_code == 502
    assert isinstance(response.json()["detail"], str)


# --- edição e versões ---


def test_manual_mode(api, make_product):
    content = create(api, make_product())
    assert content["current_version"] == 1
    assert content["current"]["origin"] == "manual"
    assert content["current"]["provider"] is None
    assert content["current"]["hashtags"] == ["#publi", "#fone"]
    assert content["issues"] == []


@pytest.mark.parametrize(
    "overrides",
    [
        {"title": ""},
        {"hook": "", "script": "", "cta": "", "caption": ""},
        {"hook": "x" * 301},
        {"caption": "x" * 2201},
        {"hashtags": ["com espaço"]},
        {"hashtags": ["#a-b"]},
        {"hashtags": ["#123"]},
        {"hashtags": [f"#tag{i}" for i in range(31)]},
        {"provider": "openai"},
        {"product_id": str(uuid.uuid4())},
    ],
)
def test_invalid_content_is_refused(api, make_product, overrides):
    payload = MANUAL | {"product_id": make_product()["id"]} | overrides
    assert api.post(URL, json=payload).status_code in {404, 422}
    assert api.get(URL).json()["total"] == 0


def test_each_edit_creates_a_version_and_old_ones_stay(api, make_product):
    content = create(api, make_product())
    second = save(api, content, hook="Segundo gancho").json()
    assert second["current_version"] == 2
    assert second["current"]["hook"] == "Segundo gancho"
    assert save(api, second).json()["current_version"] == 2  # sem mudança, sem versão nova

    path = f"{URL}/{content['id']}/versions"
    restored = api.post(f"{path}/1/restore", json={"base_version": 2}).json()
    assert restored["current_version"] == 3
    assert restored["current"]["hook"] == MANUAL["hook"]
    versions = api.get(path).json()
    assert [(v["number"], v["origin"], v["restored_from"], v["hook"]) for v in versions] == [
        (3, "restored", 1, MANUAL["hook"]),
        (2, "manual", None, "Segundo gancho"),
        (1, "manual", None, MANUAL["hook"]),
    ]
    assert api.post(f"{path}/3/restore", json={"base_version": 3}).status_code == 409
    assert api.post(f"{path}/9/restore", json={"base_version": 3}).status_code == 404


def test_stale_edit_does_not_overwrite(api, make_product):
    content = create(api, make_product())
    save(api, content, hook="Da primeira aba")
    stale = save(api, content, base_version=1, hook="Da segunda aba")
    assert stale.status_code == 409
    assert api.get(f"{URL}/{content['id']}").json()["current"]["hook"] == "Da primeira aba"


def test_parallel_edits_create_one_version(api, make_product):
    content = create(api, make_product())
    with ThreadPoolExecutor(5) as pool:
        codes = list(
            pool.map(
                lambda i: save(api, content, hook="Gancho " + "abcde"[i]).status_code, range(5)
            )
        )
    assert sorted(codes) == [200] + [409] * 4


def test_claims_need_confirmation(api, make_product):
    product = make_product()
    claim = {"hook": "Eu testei este fone"}
    payload = MANUAL | claim | {"product_id": product["id"]}
    refused = api.post(URL, json=payload)
    assert refused.status_code == 422
    assert refused.json()["detail"][0]["loc"][-1] == "claims_confirmed"
    review = api.post("/api/v1/content-reviews", json=payload).json()
    assert [(issue["kind"], issue["excerpt"]) for issue in review] == [("experience", "testei")]

    saved = api.post(URL, json=payload | {"claims_confirmed": True}).json()
    assert saved["current"]["claims_confirmed_at"]
    assert saved["issues"] == review
    assert save(api, saved, cta="Outro convite").status_code == 422


def test_price_change_flags_old_content(api, make_product):
    product = make_product()
    draft = drafts(api, product, include_price=True, count=1).json()[0]
    content = create(api, product, **draft, provider="templates", model="presentation")
    assert content["issues"] == []
    api.patch(f"/api/v1/products/{product['id']}", json={"price": "80"})
    issues = api.get(f"{URL}/{content['id']}").json()["issues"]
    assert {(issue["kind"], issue["excerpt"]) for issue in issues} == {("number", "100,00")}


def test_delete_restore_list_and_history(api, make_product):
    product = make_product()
    content = create(api, product)
    path = f"{URL}/{content['id']}"
    assert api.get(URL, params={"q": "conheca FONE"}).json()["total"] == 1
    assert api.get(URL, params={"product_id": str(uuid.uuid4())}).json()["total"] == 0
    assert api.delete(path).status_code == 204
    assert save(api, content, hook="x").status_code == 404
    assert api.get(URL).json()["total"] == 0
    assert api.get(URL, params={"deleted": True}).json()["total"] == 1
    assert api.post(f"{path}/restore").status_code == 200
    assert api.post(f"{path}/restore").status_code == 409

    save(api, content, hook="Novo gancho")
    params = {"product_id": product["id"], "entity_type": "content"}
    events = api.get("/api/v1/history", params=params).json()["items"]
    assert [event["action"] for event in events] == ["updated", "restored", "deleted", "created"]
    assert events[0]["changes"] == {"version": {"from": "1", "to": "2"}}


def test_content_follows_product_deletion(api, make_product):
    product = make_product()
    content = create(api, product)
    api.delete(f"/api/v1/products/{product['id']}")
    assert api.get(f"{URL}/{content['id']}").status_code == 404
    assert api.get(URL).json()["total"] == 0
    assert drafts(api, product).status_code == 404
    api.post(f"/api/v1/products/{product['id']}/restore")
    assert api.get(f"{URL}/{content['id']}").json()["current"]["hook"] == MANUAL["hook"]


# --- permissões ---


def test_visitor_and_other_sites_are_refused(api, new_client, make_product):
    product = make_product()
    content = create(api, product)
    stranger = new_client()
    path = f"{URL}/{content['id']}"
    for response in (
        stranger.get(path),
        stranger.get(f"{path}/versions"),
        save(stranger, content, hook="Invadido"),
        drafts(stranger, product),
        stranger.delete(path),
        stranger.get("/api/v1/media"),
    ):
        assert response.status_code == 401
        assert MANUAL["hook"] not in response.text
    assert api.delete(path, headers={"Origin": "http://evil.example"}).status_code == 403
    assert api.get(path).json()["current_version"] == 1
