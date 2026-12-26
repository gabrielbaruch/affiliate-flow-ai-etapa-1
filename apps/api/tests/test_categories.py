URL = "/api/v1/categories"


def test_crud(api):
    created = api.post(URL, json={"name": " Eletrônicos "})
    assert created.status_code == 201
    category = created.json()
    assert category["name"] == "Eletrônicos"
    assert api.get(URL).json() == [category | {"product_count": 0}]

    path = f"{URL}/{category['id']}"
    assert api.patch(path, json={"name": "Tecnologia"}).json()["name"] == "Tecnologia"
    assert api.delete(path).status_code == 204
    assert api.get(URL).json() == []
    assert api.delete(path).status_code == 404

    events = api.get("/api/v1/history", params={"entity_type": "category"}).json()["items"]
    assert [event["action"] for event in events] == ["deleted", "updated", "created"]


def test_names_are_unique_ignoring_case_and_accents(api):
    first = api.post(URL, json={"name": "Eletrônicos"}).json()
    other = api.post(URL, json={"name": "Casa"}).json()
    assert api.post(URL, json={"name": "ELETRONICOS"}).status_code == 409
    assert api.patch(f"{URL}/{other['id']}", json={"name": "eletrônicos"}).status_code == 409
    api.delete(f"{URL}/{first['id']}")
    assert api.post(URL, json={"name": "eletronicos"}).status_code == 201


def test_category_in_use_cannot_be_deleted(api, make_product):
    category = api.post(URL, json={"name": "Casa"}).json()
    make_product(category_id=category["id"])
    assert api.get(URL).json()[0]["product_count"] == 1
    response = api.delete(f"{URL}/{category['id']}")
    assert response.status_code == 409
    assert "1 produto" in response.json()["detail"]


def test_validation(api):
    for payload in ({}, {"name": ""}, {"name": "x" * 81}, {"name": "Casa", "extra": 1}):
        assert api.post(URL, json=payload).status_code == 422
