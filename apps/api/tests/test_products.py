import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import text

URL = "/api/v1/products"
MISSING = f"{URL}/{uuid.uuid4()}"


def history(api, product_id):
    items = api.get("/api/v1/history", params={"product_id": product_id}).json()["items"]
    return [(event["entity_type"], event["action"], event["changes"]) for event in items]


def names(api, **params):
    response = api.get(URL, params=params)
    assert response.status_code == 200, response.text
    return [item["name"] for item in response.json()["items"]]


def test_create_and_read(api):
    category = api.post("/api/v1/categories", json={"name": "Áudio"}).json()
    payload = {
        "name": "  Fone Bluetooth ",
        "platform": "mercado_livre",
        "product_url": "https://produto.mercadolivre.com.br/MLB-123456-fone-_JM",
        "category_id": category["id"],
        "price": "199.90",
        "commission_percent": "12.5",
        "notes": "Cor preta",
    }
    created = api.post(URL, json=payload)
    assert created.status_code == 201
    body = api.get(f"{URL}/{created.json()['id']}").json()
    assert body["name"] == "Fone Bluetooth"
    assert body["price"] == "199.90"
    assert body["commission_percent"] == "12.50"
    assert body["external_id"] == "MLB123456"
    assert body["category"] == category
    assert body["links"] == body["media"] == body["features"] == []
    assert float(body["score"]["value"]) > 0


def test_commission_is_never_filled_in(api, make_product):
    product = make_product(commission_percent=None)
    assert product["commission_percent"] is None
    assert product["score"]["value"] is None
    assert product["score"]["missing"] == ["commission_percent"]


@pytest.mark.parametrize(
    ("change", "field"),
    [
        ({"name": " "}, "name"),
        ({"name": "x" * 201}, "name"),
        ({"name": "nulo\x00aqui"}, "name"),
        ({"platform": "amazon"}, "platform"),
        ({"product_url": "https://evil.example/x-i.1.2"}, "product_url"),
        ({"platform": "mercado_livre"}, "product_url"),
        ({"price": "0"}, "price"),
        ({"price": "-1"}, "price"),
        ({"price": "1.999"}, "price"),
        ({"price": "10000000"}, "price"),
        ({"price": "NaN"}, "price"),
        ({"price": None}, "price"),
        ({"commission_percent": "100.01"}, "commission_percent"),
        ({"commission_percent": "-1"}, "commission_percent"),
        ({"category_id": str(uuid.uuid4())}, "category_id"),
        ({"score": 100}, "score"),
        ({"features": ["Eu uso todo dia e gostei"]}, "features"),
        ({"features": ["Clientes adoram"]}, "features"),
        ({"features": ["x" * 201]}, 0),
        ({"features": ["ok"] * 21}, "features"),
    ],
)
def test_create_validation(api, change, field):
    payload = {
        "name": "Fone",
        "platform": "shopee",
        "product_url": "https://shopee.com.br/Fone-i.1.2",
        "price": "10",
    } | change
    response = api.post(URL, json=payload)
    assert response.status_code == 422
    assert response.json()["detail"][0]["loc"][-1] == field
    assert api.get(URL).json()["total"] == 0


def test_update_changes_only_sent_fields_and_logs(api, make_product):
    product = make_product(notes="original")
    path = f"{URL}/{product['id']}"
    updated = api.patch(path, json={"price": "89.90", "name": product["name"]}).json()
    assert (updated["price"], updated["notes"]) == ("89.90", "original")
    assert history(api, product["id"])[0] == (
        "product",
        "updated",
        {"price": {"from": "100.00", "to": "89.90"}},
    )
    # Salvar sem mudar nada não polui o histórico.
    before = len(history(api, product["id"]))
    assert api.patch(path, json={"price": "89.9"}).status_code == 200
    assert len(history(api, product["id"])) == before

    cleared = api.patch(path, json={"commission_percent": None, "notes": None}).json()
    assert cleared["commission_percent"] is None and cleared["notes"] is None


@pytest.mark.parametrize(
    "payload",
    [
        {"name": None},
        {"price": None},
        {"product_url": None},
        {"platform": "mercado_livre"},
        {"product_url": "https://produto.mercadolivre.com.br/MLB-1-x"},
        {"price": "0"},
    ],
)
def test_update_validation(api, make_product, payload):
    product = make_product()
    path = f"{URL}/{product['id']}"
    assert api.patch(path, json=payload).status_code == 422
    assert api.get(path).json()["updated_at"] == product["updated_at"]


def test_only_value_changes_refresh_checked_date(api, make_product, db):
    product = make_product()
    path = f"{URL}/{product['id']}"
    old = datetime.now(UTC) - timedelta(days=20)
    db.execute(text("UPDATE products SET values_checked_at = :old"), {"old": old})
    db.commit()

    def checked():
        return datetime.fromisoformat(api.get(path).json()["values_checked_at"])

    api.patch(path, json={"name": "Outro nome"})
    assert checked() == old
    assert api.post(f"{path}/confirm-values").status_code == 200
    assert checked() > old
    assert history(api, product["id"])[0][1] == "values_confirmed"


def test_soft_delete_and_restore(api, make_product, db):
    product = make_product()
    path = f"{URL}/{product['id']}"
    assert api.delete(path).status_code == 204
    assert db.scalar(text("SELECT count(*) FROM products WHERE deleted_at IS NOT NULL")) == 1

    assert names(api) == []
    assert names(api, deleted=True) == [product["name"]]
    assert api.get(path).json()["deleted_at"]
    assert api.delete(path).status_code == 404
    assert api.patch(path, json={"name": "Novo"}).status_code == 404

    assert api.post(f"{path}/restore").json()["deleted_at"] is None
    assert api.post(f"{path}/restore").status_code == 409
    assert names(api) == [product["name"]]
    assert [event[1] for event in history(api, product["id"])] == ["restored", "deleted", "created"]


def test_same_listing_cannot_be_registered_twice(api, make_product):
    first = make_product(product_url="https://shopee.com.br/Fone-i.1.2")
    duplicate = {
        "name": "Copia",
        "platform": "shopee",
        "product_url": "https://shopee.com.br/product/1/2?origem=x",
        "price": "5",
    }
    assert api.post(URL, json=duplicate).status_code == 409
    api.delete(f"{URL}/{first['id']}")
    assert api.post(URL, json=duplicate).status_code == 201
    # Restaurar o primeiro criaria a duplicidade.
    assert api.post(f"{URL}/{first['id']}/restore").status_code == 409


def test_duplicate_on_update_is_a_conflict(api, make_product):
    category = api.post("/api/v1/categories", json={"name": "Casa"}).json()
    make_product(product_url="https://shopee.com.br/Fone-i.1.2")
    other = make_product()
    payload = {"product_url": "https://shopee.com.br/x-i.1.2", "category_id": category["id"]}
    assert api.patch(f"{URL}/{other['id']}", json=payload).status_code == 409
    assert api.get(f"{URL}/{other['id']}").json()["category"] is None


def test_parallel_creation_registers_once(api):
    payload = {
        "name": "Fone",
        "platform": "shopee",
        "product_url": "https://shopee.com.br/Fone-i.1.2",
        "price": "5",
    }
    with ThreadPoolExecutor(6) as pool:
        codes = list(pool.map(lambda _: api.post(URL, json=payload).status_code, range(6)))
    assert sorted(codes) == [201] + [409] * 5


def test_restore_drops_category_deleted_meanwhile(api, make_product):
    category = api.post("/api/v1/categories", json={"name": "Áudio"}).json()
    product = make_product(category_id=category["id"])
    api.delete(f"{URL}/{product['id']}")
    assert api.delete(f"/api/v1/categories/{category['id']}").status_code == 204
    assert api.post(f"{URL}/{product['id']}/restore").json()["category"] is None
    assert history(api, product["id"])[0][2] == {"category": {"from": "Áudio", "to": None}}


def test_search(api, make_product):
    make_product(name="Cafeteira Elétrica", notes="110 volts")
    make_product(name="Fone 100% algodão", product_url="https://shopee.com.br/x-i.77.88")
    assert names(api, q="eletrica CAFE") == ["Cafeteira Elétrica"]
    assert names(api, q="110") == ["Cafeteira Elétrica"]
    assert names(api, q="77.88") == ["Fone 100% algodão"]
    assert names(api, q="100%") == ["Fone 100% algodão"]
    assert names(api, q="_") == []
    assert names(api, q="' OR 1=1 --") == []
    assert len(names(api, q="  ")) == 2


def test_filters_and_sorting(api, make_product):
    category = api.post("/api/v1/categories", json={"name": "Casa"}).json()
    make_product(name="Barato", price="10", commission_percent="5", category_id=category["id"])
    make_product(name="Medio", price="50", commission_percent=None)
    linked = make_product(
        name="Caro",
        price="500",
        commission_percent="15",
        platform="mercado_livre",
        product_url="https://www.mercadolivre.com.br/x/p/MLB99",
    )
    link = {"url": "https://meli.la/abc123", "official_confirmed": True}
    assert api.post(f"{URL}/{linked['id']}/affiliate-links", json=link).status_code == 201

    assert names(api, platform="mercado_livre") == ["Caro"]
    assert names(api, category_id=category["id"]) == ["Barato"]
    assert names(api, min_price="10", max_price="50", sort="price_asc") == ["Barato", "Medio"]
    assert names(api, min_commission="5", sort="name") == ["Barato", "Caro"]
    assert names(api, has_link=True) == ["Caro"]
    assert names(api, has_link=False, sort="price_desc") == ["Medio", "Barato"]
    assert names(api, sort="recent") == ["Caro", "Medio", "Barato"]
    assert names(api, sort="commission") == ["Caro", "Barato", "Medio"]
    assert names(api, sort="score") == ["Caro", "Barato", "Medio"]
    assert api.get(URL, params={"sort": "vendas"}).status_code == 422
    assert api.get(URL, params={"page": 0}).status_code == 422


@pytest.mark.parametrize("sort", ["recent", "score"])
def test_pagination_covers_everything_once(api, make_product, sort):
    created = {make_product(name=f"Produto {i}")["id"] for i in range(5)}
    seen = []
    for page in (1, 2, 3):
        body = api.get(URL, params={"page": page, "page_size": 2, "sort": sort}).json()
        assert body["total"] == 5
        seen += [item["id"] for item in body["items"]]
    assert len(seen) == 5 and set(seen) == created


def test_unknown_product(api):
    assert api.get(MISSING).status_code == 404
    assert api.patch(MISSING, json={"name": "Novo"}).status_code == 404
    assert api.delete(MISSING).status_code == 404
    assert api.post(f"{MISSING}/restore").status_code == 404


def test_features_are_stored_searchable_and_logged(api, make_product):
    product = make_product(features=["Bateria de 20 horas", "Cor preta", "Cor preta"])
    assert product["features"] == ["Bateria de 20 horas", "Cor preta"]
    assert names(api, q="bateria") == [product["name"]]
    path = f"{URL}/{product['id']}"
    assert api.patch(path, json={"features": []}).json()["features"] == []
    assert history(api, product["id"])[0][2] == {
        "features": {"from": ["Bateria de 20 horas", "Cor preta"], "to": []}
    }


def test_address_is_saved_clean(api, make_product):
    product = make_product(product_url="Olha: http://m.shopee.com.br/Fone-Dobrável-i.7.8?a=1")
    assert product["product_url"] == "https://shopee.com.br/Fone-Dobr%C3%A1vel-i.7.8?a=1"
    assert product["external_id"] == "7.8"


def test_edit_does_not_overwrite_another_tab(api, make_product):
    product = make_product()
    path = f"{URL}/{product['id']}"
    seen = {"base_updated_at": product["updated_at"]}
    first = api.patch(path, json=seen | {"notes": "aba 1"})
    assert first.status_code == 200
    second = api.patch(path, json=seen | {"notes": "aba 2"})
    assert second.status_code == 409
    assert "outra aba" in second.json()["detail"]
    assert api.get(path).json()["notes"] == "aba 1"
    current = {"base_updated_at": first.json()["updated_at"], "notes": "aba 2"}
    assert api.patch(path, json=current).status_code == 200


def test_same_product_under_another_address_is_pointed_out(api, make_product):
    ad = make_product(name="Fone Azul")
    catalog = make_product(name="FONE AZUL")
    make_product(name="Fone Verde")
    make_product(
        name="Fone Azul",
        platform="mercado_livre",
        product_url="https://produto.mercadolivre.com.br/MLB-99-fone",
    )
    similar = api.get(f"{URL}/{catalog['id']}").json()["similar"]
    assert similar == [{"id": ad["id"], "name": "Fone Azul"}]
    api.delete(f"{URL}/{ad['id']}")
    assert api.get(f"{URL}/{catalog['id']}").json()["similar"] == []


def test_length_errors_are_in_portuguese(api):
    payload = {"name": "F", "platform": "shopee", "product_url": "x", "price": "1"}
    response = api.post(URL, json=payload | {"features": ["x" * 201] + ["ok"] * 25})
    messages = [error["msg"] for error in response.json()["detail"]]
    assert "O mínimo é de 2 caracteres." in messages
    assert "O máximo é de 20 itens." in messages
    response = api.post(URL, json=payload | {"features": ["x" * 201]})
    assert "O máximo é de 200 caracteres." in [e["msg"] for e in response.json()["detail"]]
