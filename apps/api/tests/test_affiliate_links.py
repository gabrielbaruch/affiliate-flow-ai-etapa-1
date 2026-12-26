import pytest

LINKS = "/api/v1/affiliate-links"
VALID = {"url": "https://s.shopee.com.br/AbC123", "official_confirmed": True}


def add(api, product, **overrides):
    return api.post(f"/api/v1/products/{product['id']}/affiliate-links", json=VALID | overrides)


def test_crud_and_history(api, make_product):
    product = make_product()
    created = add(api, product, label="Instagram")
    assert created.status_code == 201
    link = created.json()
    listed = api.get(LINKS).json()
    assert listed["total"] == 1
    assert listed["items"][0]["product"]["name"] == product["name"]

    path = f"{LINKS}/{link['id']}"
    assert api.patch(path, json={"label": "Stories"}).json()["label"] == "Stories"
    changed = {"url": "https://s.shopee.com.br/Novo99", "official_confirmed": True}
    assert api.patch(path, json=changed).json()["url"] == changed["url"]

    assert api.delete(path).status_code == 204
    assert api.delete(path).status_code == 404
    assert api.patch(path, json={"label": "x"}).status_code == 404
    assert api.get(LINKS).json()["total"] == 0

    params = {"product_id": product["id"], "entity_type": "affiliate_link"}
    events = api.get("/api/v1/history", params=params).json()["items"]
    assert [event["action"] for event in events] == ["deleted", "updated", "updated", "created"]
    assert events[1]["changes"]["url"] == {"from": VALID["url"], "to": changed["url"]}


@pytest.mark.parametrize(
    "overrides",
    [
        {"official_confirmed": False},
        {"official_confirmed": None},
        {"url": "https://shopee.com.br/Fone-i.1.2"},
        {"url": "https://meli.la/AbC123"},
        {"url": "javascript:alert(1)"},
        {"label": "x" * 81},
    ],
)
def test_invalid_links_are_refused(api, make_product, overrides):
    assert add(api, make_product(), **overrides).status_code == 422
    assert api.get(LINKS).json()["total"] == 0


def test_replacing_url_requires_new_confirmation(api, make_product):
    link = add(api, make_product()).json()
    response = api.patch(f"{LINKS}/{link['id']}", json={"url": "https://s.shopee.com.br/Outro1"})
    assert response.status_code == 422


def test_link_is_unique_while_active(api, make_product):
    first, second = make_product(), make_product()
    link = add(api, first).json()
    assert add(api, second).status_code == 409
    api.delete(f"{LINKS}/{link['id']}")
    assert add(api, second).status_code == 201


def test_links_follow_product_deletion(api, make_product):
    product = make_product()
    link = add(api, product).json()
    api.delete(f"/api/v1/products/{product['id']}")
    assert api.get(LINKS).json()["total"] == 0
    assert add(api, product, url="https://s.shopee.com.br/Outro1").status_code == 404
    assert api.patch(f"{LINKS}/{link['id']}", json={"label": "x"}).status_code == 404
    restored = api.post(f"/api/v1/products/{product['id']}/restore").json()
    assert [item["id"] for item in restored["links"]] == [link["id"]]


def test_search_and_platform_filter(api, make_product):
    add(api, make_product(name="Cafeteira"), label="Stories")
    add(api, make_product(name="Relógio"), url="https://s.shopee.com.br/Zzz999")

    def total(**params):
        return api.get(LINKS, params=params).json()["total"]

    assert total(q="relogio") == total(q="zzz999") == total(q="stories") == 1
    assert total(platform="shopee") == 2
    assert total(platform="mercado_livre") == 0


def test_link_raises_score(api, make_product):
    product = make_product()
    add(api, product)
    after = api.get(f"/api/v1/products/{product['id']}").json()
    assert float(after["score"]["value"]) == float(product["score"]["value"]) + 10
