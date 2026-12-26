"""Conversão assistida: pedidos, pareamento dos links colados e gravação."""

import uuid
from concurrent.futures import ThreadPoolExecutor

import pytest
from sqlalchemy import text

from app.modules.platforms.rules import recognize_url
from tests.conftest import run_alembic

URL = "/api/v1/conversions"
LIVRE = "https://produto.mercadolivre.com.br/MLB-123456-suporte-_JM"


def short(code):
    return f"https://s.shopee.com.br/{code}"


def opened(api, *products):
    response = api.post(URL, json={"product_ids": [product["id"] for product in products]})
    assert response.status_code == 201, response.text
    by_product = {item["product"]["id"]: item for item in response.json()}
    return [by_product[product["id"]] for product in products]


def match(api, conversions, pasted, status=200, platform="shopee"):
    ids = [item["id"] for item in conversions]
    payload = {"platform": platform, "conversion_ids": ids, "text": pasted}
    response = api.post(f"{URL}/match", json=payload)
    assert response.status_code == status, response.text
    return response.json()


def pairs_of(result):
    return [(m["kind"], m["conversion_id"]) for m in result["matches"]]


def complete(api, *pairs, status=200, **extra):
    payload = {
        "pairs": [{"conversion_id": item["id"], "url": url} for item, url in pairs],
        "official_confirmed": True,
    } | extra
    response = api.post(f"{URL}/complete", json=payload)
    assert response.status_code == status, response.text
    return response.json()


def links_of(api, product):
    return [link["url"] for link in api.get(f"/api/v1/products/{product['id']}").json()["links"]]


def test_assistants_point_to_official_places_and_nothing_is_automatic(api):
    assistants = {item["platform"]: item for item in api.get(f"{URL}/assistants").json()}
    assert set(assistants) == {"shopee", "mercado_livre"}
    assert assistants["shopee"]["portal_url"].startswith("https://affiliate.shopee.com.br/")
    assert assistants["mercado_livre"]["portal_url"].startswith("https://www.mercadolivre.com.br/")
    assert all(item["automatic_unavailable_reason"] for item in assistants.values())


def test_full_path_keeps_original_and_converted(api, make_product):
    product = make_product()
    [request] = opened(api, product)
    assert (request["status"], request["original_url"]) == ("open", product["product_url"])
    result = match(api, [request], short("ABCD1"))
    assert pairs_of(result) == [("identified", request["id"])]
    assert links_of(api, product) == []

    [done] = complete(api, (request, short("ABCD1")), label="TikTok")
    assert (done["status"], done["converted_url"]) == ("completed", short("ABCD1"))
    [link] = api.get(f"/api/v1/products/{product['id']}").json()["links"]
    assert (link["url"], link["label"]) == (short("ABCD1"), "TikTok")

    # O histórico não muda se o link ou o produto mudar depois.
    api.delete(f"/api/v1/affiliate-links/{link['id']}")
    api.patch(
        f"/api/v1/products/{product['id']}", json={"product_url": "https://shopee.com.br/x-i.8.8"}
    )
    [kept] = api.get(URL, params={"product_id": product["id"]}).json()["items"]
    assert (kept["original_url"], kept["converted_url"]) == (product["product_url"], short("ABCD1"))
    events = api.get("/api/v1/history", params={"entity_type": "affiliate_link"}).json()["items"]
    assert [event["action"] for event in events] == ["deleted", "created"]


def test_opening_again_reuses_the_request(api, make_product):
    product = make_product()
    [first], [second] = opened(api, product), opened(api, product, product)[:1]
    assert first["id"] == second["id"]
    # Se a página do produto mudou, o pedido antigo não serve mais.
    path = f"/api/v1/products/{product['id']}"
    api.patch(path, json={"product_url": "https://shopee.com.br/outro-i.5.5"})
    complete(api, (first, short("ABCD1")), status=409)
    [third] = opened(api, product)
    assert third["id"] != first["id"]
    statuses = [i["status"] for i in api.get(URL).json()["items"]]
    assert sorted(statuses) == ["cancelled", "open"]


def test_open_refuses_missing_and_too_many(api, make_product):
    product = make_product()
    ids = [product["id"], str(uuid.uuid4())]
    assert api.post(URL, json={"product_ids": ids}).status_code == 404
    assert api.post(URL, json={"product_ids": []}).status_code == 422
    many = [str(uuid.uuid4()) for _ in range(101)]
    assert api.post(URL, json={"product_ids": many}).status_code == 422
    assert api.get(URL).json()["total"] == 0


def test_open_list_follows_the_name(api, make_product):
    opened(api, *(make_product(name=name) for name in ("Vela", "abajur", "Mesa")))
    items = api.get(URL, params={"status": "open"}).json()["items"]
    assert [item["product"]["name"] for item in items] == ["abajur", "Mesa", "Vela"]


# --- pareamento ---


def test_order_is_used_only_when_every_request_has_a_link(api, make_product):
    requests = opened(api, make_product(), make_product(), make_product())
    codes = [short(f"CODE{n}") for n in range(3)]
    # A ordem que vale é a da lista copiada, não a do banco.
    backwards = requests[::-1]
    assert pairs_of(match(api, backwards, "\n".join(codes))) == [
        ("order", item["id"]) for item in backwards
    ]
    fewer = match(api, requests, "\n".join(codes[:2]))
    assert pairs_of(fewer) == [("unknown", None)] * 2
    assert "Escolha" in fewer["matches"][0]["message"]
    # Um link recusado no meio desloca os demais.
    broken = match(api, requests, "\n".join([codes[0], "https://x.example/a", codes[1], codes[2]]))
    assert [kind for kind, _ in pairs_of(broken)] == ["unknown", "refused", "unknown", "unknown"]


def test_line_with_the_product_page_is_identified(api, make_product):
    first, second = make_product(), make_product()
    requests = opened(api, first, second)
    sheet = "\n".join(
        [
            "Nome,Link,Offer Link",
            f'"Fone, azul",{second["product_url"]},{short("SEG1")}',
            f"Capa,{first['product_url']},{short('PRI1')}",
        ]
    )
    result = match(api, requests, sheet)
    assert pairs_of(result) == [
        ("identified", requests[1]["id"]),
        ("identified", requests[0]["id"]),
    ]
    assert result["ignored_lines"] == 1

    other = match(api, requests, f"https://shopee.com.br/x-i.7.7;{short('OUT1')}")
    assert other["matches"][0]["kind"] == "refused"
    twice = "\n".join(f"{first['product_url']} {short(code)}" for code in ("UM11", "DOIS"))
    assert pairs_of(match(api, requests, twice)) == [("unknown", None)] * 2


def test_known_repeated_and_foreign_links_are_refused(api, make_product):
    owner, target = make_product(name="Dono"), make_product()
    link = {"url": short("USADO"), "official_confirmed": True}
    api.post(f"/api/v1/products/{owner['id']}/affiliate-links", json=link)
    requests = opened(api, target)
    pasted = "\n".join([short("USADO"), "https://meli.la/abc123", short("NOVO1"), short("NOVO1")])
    result = match(api, requests, pasted)
    messages = [m["message"] or "" for m in result["matches"]]
    assert "cadastrado em: Dono" in messages[0]
    assert "outra plataforma" in messages[1]
    assert "repetido" in messages[3]
    assert match(api, requests, "sem link nenhum") == {"matches": [], "ignored_lines": 1}


def test_match_needs_open_requests_of_the_platform(api, make_product):
    requests = opened(api, make_product())
    match(api, requests, "https://meli.la/abc123", 409, platform="mercado_livre")
    assert api.post(f"{URL}/{requests[0]['id']}/cancel").json()["status"] == "cancelled"
    assert api.post(f"{URL}/{requests[0]['id']}/cancel").status_code == 409
    match(api, requests, short("ABCD1"), 409)


# --- gravação ---


@pytest.mark.parametrize("confirmed", [False, None])
def test_confirmation_is_required(api, make_product, confirmed):
    product = make_product()
    [request] = opened(api, product)
    complete(api, (request, short("ABCD1")), status=422, official_confirmed=confirmed)
    assert links_of(api, product) == []


def test_batch_is_all_or_nothing(api, make_product):
    first, second = make_product(), make_product()
    a, b = opened(api, first, second)
    complete(api, (a, short("ABCD1")), (b, "https://shopee.com.br/x-i.1.1"), status=422)
    complete(api, (a, short("ABCD1")), (b, "https://meli.la/abc123"), status=422)
    complete(api, (a, short("ABCD1")), (b, short("ABCD1")), status=422)
    complete(api, (a, short("ABCD1")), (a, short("ABCD2")), status=422)
    link = {"url": short("USADO"), "official_confirmed": True}
    other = make_product()
    api.post(f"/api/v1/products/{other['id']}/affiliate-links", json=link)
    complete(api, (a, short("ABCD1")), (b, short("USADO")), status=409)
    assert links_of(api, first) == links_of(api, second) == []
    assert api.get(URL, params={"status": "open"}).json()["total"] == 2
    complete(api, (a, short("ABCD1")), (b, short("ABCD2")))
    assert (links_of(api, first), links_of(api, second)) == ([short("ABCD1")], [short("ABCD2")])


def test_deleted_product_is_explained(api, make_product):
    product = make_product(name="Sumiu")
    [request] = opened(api, product)
    api.delete(f"/api/v1/products/{product['id']}")
    assert "excluído: Sumiu" in str(complete(api, (request, short("ABCD1")), status=409))


def test_simultaneous_requests_and_completions(api, make_product):
    product = make_product()
    with ThreadPoolExecutor(4) as pool:
        found = list(pool.map(lambda _: opened(api, product)[0]["id"], range(4)))
        assert len(set(found)) == 1
        payload = {
            "pairs": [{"conversion_id": found[0], "url": short("ABCD1")}],
            "official_confirmed": True,
        }
        codes = list(
            pool.map(lambda _: api.post(f"{URL}/complete", json=payload).status_code, range(4))
        )
    assert sorted(codes) == [200, 409, 409, 409]
    assert links_of(api, product) == [short("ABCD1")]


def test_mercado_livre_path(api, make_product):
    product = make_product(platform="mercado_livre", product_url=LIVRE)
    requests = opened(api, product)
    pasted = "https://mercadolivre.com/sec/1AbCdEf"
    assert recognize_url(pasted).is_affiliate
    assert pairs_of(match(api, requests, pasted, platform="mercado_livre"))[0][0] == "identified"
    complete(api, (requests[0], pasted))
    assert links_of(api, product) == [pasted]


def test_nothing_opens_an_address(api, make_product, monkeypatch):
    requests = opened(api, make_product())

    def refuse(*args, **kwargs):
        raise AssertionError("O assistente tentou resolver um endereço.")

    monkeypatch.setattr("socket.getaddrinfo", refuse)
    match(api, requests, short("ABCD1"))


def test_links_survive_the_migration_round_trip(api, make_product, owner_engine):
    product = make_product()
    [request] = opened(api, product)
    complete(api, (request, short("ABCD1")))

    def links():
        with owner_engine.connect() as connection:
            return connection.execute(text("SELECT * FROM affiliate_links")).all()

    before = links()
    try:
        assert run_alembic("downgrade", "0007").returncode == 0
        assert links() == before
    finally:
        result = run_alembic("upgrade", "head")
        assert result.returncode == 0, result.stderr
    assert links() == before
