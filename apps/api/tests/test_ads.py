"""Do link ao anúncio: cadastro automático, análise, textos, roteiro e montagem."""

import re

import pytest
from sqlalchemy import text

from app.modules.ads import reading, script
from app.modules.ads.analysis import build_insight
from app.modules.ads.knowledge import GENERIC, NICHES, TRAITS, find_niche
from app.modules.content.brief import Brief
from app.modules.content.claims import find_issues
from app.modules.content.service import review
from app.modules.platforms.rules import Platform
from tests.fake_voice import FakeVoice
from tests.samples import photo
from tests.test_video import add_media

START = "/api/v1/ads/start"
SHOPEE = "https://shopee.com.br/Fone-de-Ouvido-Bluetooth-Sem-Fio-Dobrável-40h-i.123.456"
MERCADO = "https://produto.mercadolivre.com.br/MLB-123456-air-fryer-eletrica-5l-bivolt-_JM"
AFFILIATE = "https://s.shopee.com.br/Abc123"


def begin(api, link, status=201, **values):
    response = api.post(START, json={"link": link} | values)
    assert response.status_code == status, response.text
    return response.json()


def product_of(api, started):
    return api.get(f"/api/v1/products/{started['product_id']}").json()


def analysis(api, started):
    response = api.get(f"/api/v1/products/{started['product_id']}/analysis")
    assert response.status_code == 200, response.text
    body = response.json()
    return body, *({f["key"]: f["items"] for f in body[k]} for k in ("confirmed", "suggested"))


def write(api, started, kind, status=200, **values):
    response = api.post(
        f"/api/v1/products/{started['product_id']}/ads", json={"kind": kind} | values
    )
    assert response.status_code == status, response.text
    return response.json()


def error(body):
    return body["detail"][0]["loc"][-1], body["detail"][0]["msg"]


# --- cadastro ---


def test_shopee_link_alone_registers_the_product(api):
    started = begin(api, f"Olha que legal: {SHOPEE}?sp_atk=1")
    product = product_of(api, started)
    assert started["created"] is True
    assert (product["platform"], product["external_id"]) == ("shopee", "123.456")
    assert product["name"] == "Fone de Ouvido Bluetooth Sem Fio Dobrável 40h"
    assert product["features"] == ["Bluetooth", "Sem fio", "Dobrável", "40h"]
    assert (product["price"], product["commission_percent"]) == (None, None)
    assert product["category"]["name"] == "Áudio"
    sources = {field: check["source"] for field, check in product["field_checks"].items()}
    assert sources == {"name": "link", "features": "link", "category": "suggestion"}
    assert {"price", "commission_percent"} <= set(product["pending"])
    assert product["score"]["value"] is None
    history = api.get("/api/v1/history", params={"product_id": product["id"]}).json()["items"]
    assert [event["action"] for event in history] == ["created"]


def test_mercado_livre_links(api):
    product = product_of(api, begin(api, MERCADO))
    assert (product["platform"], product["external_id"]) == ("mercado_livre", "MLB123456")
    # A loja tira os acentos do endereço.
    assert product["name"] == "Air fryer elétrica 5l bivolt"
    assert product["category"]["name"] == "Eletroportáteis"
    catalog = begin(api, "https://www.mercadolivre.com.br/garrafa-termica-inox-500ml/p/MLB99")
    assert catalog["name"] == "Garrafa térmica inox 500ml"


@pytest.mark.parametrize(
    ("link", "reason"),
    [
        ("https://www.amazon.com.br/dp/B0", "Só são aceitos endereços"),
        ("https://shopee.com.br/cart", "não é página de produto"),
        ("https://evilshopee.com.br/x-i.1.2", "Só são aceitos endereços"),
        ("https://br.shp.ee/", "não diz qual é o produto"),
        ("fone bluetooth", "espaços ou caracteres"),
        ("javascript:alert(1)", "https://"),
        ("", "Preencha"),
    ],
)
def test_invalid_links_save_nothing(api, link, reason):
    field, message = error(begin(api, link, 422))
    assert field == "link"
    if link:
        assert reason in message
    assert api.get("/api/v1/products").json()["total"] == 0


def test_only_the_name_is_asked_when_the_link_does_not_have_it(api):
    link = "https://shopee.com.br/product/123/456"
    field, message = error(begin(api, link, 422))
    assert field == "name" and "Escreva só o nome" in message
    product = product_of(api, begin(api, link, name="Caneca de cerâmica 300ml"))
    assert product["field_checks"]["name"]["source"] == "manual"
    assert product["features"] == ["300ml"]


def test_repeated_link_opens_the_saved_product_and_changes_nothing(api, make_product):
    old = make_product(name="Meu nome", product_url="https://shopee.com.br/x-i.123.456")
    again = begin(api, SHOPEE, 200)
    assert again == {"product_id": old["id"], "name": "Meu nome", "created": False}
    assert product_of(api, again) == old | {"similar": []}
    filled = begin(
        api,
        SHOPEE,
        200,
        note="- Bateria de 40 horas\n- Cor preta",
        affiliate_url=AFFILIATE,
        official_confirmed=True,
    )
    product = product_of(api, filled)
    assert product["features"] == ["Bateria de 40 horas", "Cor preta"]
    assert (product["name"], product["price"]) == ("Meu nome", "100.00")
    assert [link["url"] for link in product["links"]] == [AFFILIATE]
    # Repetir tudo não duplica nem troca o que já existe.
    begin(api, SHOPEE, 200, note="- Outra", affiliate_url=AFFILIATE, official_confirmed=True)
    assert product_of(api, filled)["features"] == product["features"]
    assert len(product_of(api, filled)["links"]) == 1


def test_affiliate_link_alone(api):
    assert error(begin(api, AFFILIATE, 422))[0] == "name"
    assert error(begin(api, AFFILIATE, 422, name="Fone Azul"))[0] == "official_confirmed"
    assert api.get("/api/v1/products").json()["total"] == 0
    started = begin(api, AFFILIATE, name="Fone Azul", official_confirmed=True)
    product = product_of(api, started)
    assert [link["url"] for link in product["links"]] == [AFFILIATE]
    assert "code" not in analysis(api, started)[1]
    assert begin(api, AFFILIATE, 200)["product_id"] == started["product_id"]
    # O cadastro completo continua editável, com e sem o endereço da página.
    path = f"/api/v1/products/{product['id']}"
    same = {"product_url": product["product_url"], "price": None, "notes": "ok"}
    assert api.patch(path, json=same).status_code == 200
    changed = api.patch(path, json={"product_url": SHOPEE, "price": "10"}).json()
    assert (changed["external_id"], changed["price"]) == ("123.456", "10.00")
    assert api.patch(path, json={"price": None}).status_code == 422


def test_share_link_and_swapped_fields(api):
    shared = begin(api, "https://br.shp.ee/abc123", name="Caneca")
    assert product_of(api, shared)["links"] == []
    swapped = begin(api, AFFILIATE, affiliate_url=SHOPEE, official_confirmed=True)
    product = product_of(api, swapped)
    assert product["external_id"] == "123.456"
    assert [link["url"] for link in product["links"]] == [AFFILIATE]


def test_affiliate_link_of_another_store_or_product_keeps_nothing(api):
    wrong = begin(
        api, SHOPEE, 422, affiliate_url="https://meli.la/1AbCdEf", official_confirmed=True
    )
    assert error(wrong)[0] == "affiliate_url"
    begin(api, SHOPEE, affiliate_url=AFFILIATE, official_confirmed=True)
    other = SHOPEE.replace("456", "789")
    used = begin(api, other, 200, affiliate_url=AFFILIATE, official_confirmed=True)
    assert used["name"].startswith("Fone")
    assert api.get("/api/v1/products").json()["total"] == 1


def test_loose_note_is_never_a_feature(api):
    product = product_of(api, begin(api, SHOPEE, note="Quero focar em quem treina"))
    assert product["notes"] == "Quero focar em quem treina"
    assert "Quero focar em quem treina" not in product["features"]


@pytest.mark.parametrize(
    ("note", "expected"),
    [
        ("- Bateria de 40 horas\n• Cor: preta", ["Bateria de 40 horas", "Cor: preta"]),
        ("Potência: 20W\nMaterial: plástico", ["Potência: 20W", "Material: plástico"]),
        ("Dobrável\nCor preta\nCaixa com cabo", ["Dobrável", "Cor preta", "Caixa com cabo"]),
        ("- Eu uso todo dia\n- Quero algo jovem\n- Preto", ["Preto"]),
        ("Um produto muito bonito.", []),
        ("", []),
    ],
)
def test_features_from_copied_text(note, expected):
    assert reading.features_from_text(note) == expected


def test_words_that_deny_a_trait_are_not_a_trait():
    assert reading.features_from_name("Caixa sem bluetooth 20W") == ["20W"]


# --- análise ---


def test_analysis_separates_facts_from_suggestions(api):
    started = begin(api, SHOPEE)
    body, confirmed, suggested = analysis(api, started)
    assert confirmed["name"] == ["Fone de Ouvido Bluetooth Sem Fio Dobrável 40h"]
    assert (confirmed["platform"], confirmed["code"]) == (["Shopee"], ["123.456"])
    assert "category" not in confirmed and "price" not in confirmed
    assert suggested["category"] == ["Áudio"]
    assert set(suggested) == {
        "commercial_name",
        "category",
        "benefits",
        "differentials",
        "problem",
        "audience",
        "arguments",
        "objections",
        "demonstration",
        "scenes",
    }
    assert len(body["commercial_name"]) <= 40
    assert any("Fotos" in item for item in body["missing"])
    # Tentar de novo dá o mesmo resultado e não cadastra outra vez.
    assert analysis(api, started)[0] == body
    assert api.get("/api/v1/products").json()["total"] == 1


def test_product_without_information(api):
    started = begin(api, "https://shopee.com.br/product/1/2", name="Zorbix")
    body, confirmed, suggested = analysis(api, started)
    assert "features" not in confirmed and "category" not in suggested
    assert len(body["missing"]) == 2
    [description] = write(api, started, "description")
    assert "As informações completas estão na página do anúncio." in description["caption"]
    assert len(write(api, started, "commercial")) == 5


def test_photos_are_counted(api):
    started = begin(api, SHOPEE)
    add_media(api, photo(), title="Foto", product_ids=[started["product_id"]])
    body, *_ = analysis(api, started)
    assert body["images"] == 1
    assert not any("Fotos" in item for item in body["missing"])


def test_old_products_can_be_analyzed(api, make_product):
    old = make_product(name="Fone Bluetooth", features=["Bateria de 20 horas"])
    _, confirmed, _ = analysis(api, {"product_id": old["id"]})
    assert confirmed["price"] == ["R$ 100,00"]
    assert confirmed["features"] == ["Bateria de 20 horas"]


# --- textos ---


def test_description_has_everything_and_is_saved(api):
    started = begin(api, SHOPEE)
    [made] = write(api, started, "description")
    caption = made["caption"]
    assert caption.startswith(made["hook"]) and made["cta"] in caption
    assert "• Bluetooth" in caption and "Publicidade" in caption
    assert {"#publi", "#shopee", "#fones"} <= set(made["hashtags"])
    listed = api.get(f"/api/v1/products/{started['product_id']}/ads").json()
    assert listed == [made]
    content = api.get(f"/api/v1/contents/{made['content_id']}").json()
    assert content["issues"] == []
    assert content["product"]["id"] == started["product_id"]


def test_new_generation_keeps_edited_versions(api):
    started = begin(api, SHOPEE)
    [first] = write(api, started, "description")
    path = f"/api/v1/contents/{first['content_id']}/versions"
    fields = {k: first[k] for k in ("title", "hook", "script", "cta", "hashtags")}
    edited = fields | {"caption": "Minha versão. Publicidade.", "base_version": 1}
    assert api.post(path, json=edited).status_code == 200
    assert api.get(f"/api/v1/products/{started['product_id']}/ads").json()[0]["version"] == 2
    [again] = write(api, started, "description", variant=1)
    assert (again["content_id"], again["version"]) == (first["content_id"], 3)
    assert again["hook"] != first["hook"]
    versions = api.get(path).json()
    assert [v["caption"] for v in versions][1] == "Minha versão. Publicidade."
    # Repetir o mesmo pedido não cria versão.
    assert write(api, started, "description", variant=1)[0]["version"] == 3


def test_commercial_in_five_lengths(api):
    started = begin(api, SHOPEE)
    made = write(api, started, "commercial")
    assert [item["seconds"] for item in made] == [90, 60, 45, 30, 15]
    for item in made:
        assert "hiper-realista" in item["script"] and "vertical" in item["script"]
        scenes = script.read_scenes(item["script"])
        assert sum(seconds for seconds, _, _ in scenes) == item["seconds"]
        assert api.get(f"/api/v1/contents/{item['content_id']}").json()["issues"] == []
    assert "Base: cadastro" in made[0]["script"] and "Base: sugestão" in made[0]["script"]


def names_of(niche):
    word = re.sub(r"\(\?:|\)|\?|\\", "", niche.words.split("|")[0]) or "Zorbix"
    return word.capitalize()


@pytest.mark.parametrize("niche", [*NICHES, GENERIC], ids=lambda niche: niche.key)
def test_no_text_claims_what_the_product_does_not_support(niche):
    traits = [trait.label for trait in TRAITS]
    for features in ((), ("Bateria de 40 horas",), tuple(traits[:9]), tuple(traits[9:])):
        brief = Brief(names_of(niche), Platform.SHOPEE, niche.label or None, None, features)
        insight = build_insight(brief)
        assert insight.niche is niche
        for variant in range(5):
            assert review(brief, script.description(insight, variant)) == []
            for seconds in (15, 30, 45, 60, 90):
                fields = script.commercial(insight, seconds, variant)
                assert review(brief, fields) == [], fields.script
                lengths = [length for _, length in script.plan(insight, seconds, variant)]
                assert sum(lengths) == seconds, lengths
                assert max(lengths) <= 10
    assert find_issues({"caption": " ".join(niche.audience) + " publi"}, [], "") == []


@pytest.mark.parametrize(
    ("name", "key"),
    [
        ("Capinha para celular", "celular"),
        ("Garrafa Térmica 1L", "cozinha"),
        ("Tênis de corrida", "calcados"),
        ("Tapete para cachorro", "organizacao"),
        ("Cama para cachorro", "pet"),
        ("Livro de receitas", "geral"),
    ],
)
def test_kind_of_product(name, key):
    assert find_niche(name).key == key


# --- montagem ---


@pytest.fixture
def voice(monkeypatch):
    from app.modules.voice import registry

    fake = FakeVoice()
    monkeypatch.setattr(registry, "_providers", [fake])
    return fake


def montage(api, started, content_id, status=201, **values):
    response = api.post(
        f"/api/v1/products/{started['product_id']}/ads/montage",
        json={"content_id": content_id} | values,
    )
    assert response.status_code == status, response.text
    return response.json()


@pytest.mark.parametrize("spoken", [False, True])
def test_montage_follows_the_script_and_its_time(api, voice, spoken):
    started = begin(api, SHOPEE)
    texts = {item["seconds"]: item for item in write(api, started, "commercial")}
    assert error(montage(api, started, texts[90]["content_id"], 422))[0] == "media_id"
    media = add_media(api, photo(), title="Foto", product_ids=[started["product_id"]])
    values = {"voice": voice.voices[0].key} if spoken else {}
    for seconds in (90, 30):
        made = montage(api, started, texts[seconds]["content_id"], **values)
        video = api.get(f"/api/v1/videos/{made['video_id']}").json()
        assert video["title"].startswith("Montagem com fotos")
        assert video["content_id"] == texts[seconds]["content_id"]
        assert (video["problems"], video["issues"]) == ([], [])
        assert {scene["media_id"] for scene in video["spec"]["scenes"]} == {media["id"]}
        assert abs(made["seconds"] - seconds) <= 3
        said = [scene["caption"] for scene in video["spec"]["scenes"] if scene["caption"]]
        assert said[0] == texts[seconds]["hook"]


def test_montage_refuses_text_of_another_product(api, make_product):
    started = begin(api, SHOPEE)
    add_media(api, photo(), title="Foto", product_ids=[started["product_id"]])
    other = {"product_id": make_product()["id"]}
    foreign = write(api, other, "commercial")[0]["content_id"]
    assert error(montage(api, started, foreign, 422))[0] == "content_id"
    [description] = write(api, started, "description")
    assert error(montage(api, started, description["content_id"], 422))[0] == "content_id"


# --- proteção ---


def test_login_is_required(client):
    assert client.post(START, json={"link": SHOPEE}).status_code in (401, 403)


def test_products_without_price_everywhere(api, db):
    started = begin(api, SHOPEE)
    product_id = started["product_id"]
    assert api.get("/api/v1/products", params={"sort": "price_desc"}).json()["total"] == 1
    assert api.get("/api/v1/products", params={"sort": "score"}).json()["total"] == 1
    studio = api.get(f"/api/v1/products/{product_id}/studio").json()
    offer = next(style for style in studio["styles"] if style["key"] == "offer")
    assert "preço" in offer["unavailable_reason"]
    drafts = api.post(
        f"/api/v1/products/{product_id}/content-drafts",
        json={"model": "presentation", "include_price": True},
    )
    assert drafts.status_code == 200
    assert "Preço" not in drafts.json()[0]["script"]
    assert db.scalar(text("SELECT count(*) FROM products WHERE price IS NULL")) == 1
