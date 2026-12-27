"""Página pública: administração, o que o visitante vê e identificação dos links."""

import json
from io import BytesIO
from zipfile import ZipFile

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from tests.samples import photo
from tests.test_posts import add_link
from tests.test_video import add_media

URL = "/api/v1/landing"
PUBLIC = "/api/v1/public/landing"


def add(api, product):
    response = api.post(f"{URL}/items", json={"product_id": product["id"]})
    assert response.status_code == 201, response.text
    return next(i for i in response.json()["items"] if i["product"]["id"] == product["id"])


def put(api, item, **changes):
    fields = ("link_id", "media_id", "description", "show_price", "visible")
    payload = {field: item[field] for field in fields} | changes
    return api.put(f"{URL}/items/{item['id']}", json=payload)


def show(api, item, **changes):
    response = put(api, item, **({"visible": True} | changes))
    assert response.status_code == 200, response.text
    return next(i for i in response.json()["items"] if i["id"] == item["id"])


def publish(api, published=True, title="Achados da semana", intro="", **extra):
    payload = {"title": title, "intro": intro, "published": published} | extra
    return api.put(URL, json=payload)


@pytest.fixture
def shop(api, make_product):
    """Página publicada com um produto, link e imagem."""
    product = make_product(
        features=["Bateria de 20 horas"], notes="Margem combinada: segredo", commission_percent="13"
    )
    link = add_link(api, product)
    media = add_media(api, photo(), title="Foto", product_ids=[product["id"]])
    item = show(api, add(api, product), description="Bateria de 20 horas.")
    assert publish(api).status_code == 200
    return {"product": product, "link": link, "media": media, "item": item}


def test_page_starts_unpublished_and_needs_a_product(api, new_client, make_product):
    page = api.get(URL).json()
    assert (page["published"], page["items"]) == (False, [])
    assert new_client().get(PUBLIC).status_code == 404
    assert publish(api).status_code == 409
    item = add(api, make_product())
    # Entra oculto e sem link: ainda não há o que publicar.
    assert (item["visible"], item["link_id"]) == (False, None)
    assert publish(api).status_code == 409
    assert put(api, item, visible=True).status_code == 422


def test_visitor_sees_only_public_data(shop, new_client):
    visitor = new_client()
    response = visitor.get(PUBLIC)
    assert response.status_code == 200
    page = response.json()
    assert page["title"] == "Achados da semana"
    (item,) = page["items"]
    assert set(item) == {
        "id",
        "name",
        "description",
        "platform",
        "platform_name",
        "url",
        "destination",
        "has_image",
        "image_credit",
        "price",
        "price_checked_at",
    }
    assert item["url"] == shop["link"]["url"]
    assert (item["destination"], item["platform_name"]) == ("s.shopee.com.br", "Shopee")
    assert item["price"] == "100.00"
    for private in ("segredo", "13", shop["product"]["id"], shop["link"]["id"], "admin@"):
        assert private not in json.dumps(item | {"id": "", "price_checked_at": ""})
    image = visitor.get(f"{PUBLIC}/items/{item['id']}/image")
    assert image.status_code == 200 and image.headers["content-type"] == "image/webp"
    full = visitor.get(f"{PUBLIC}/items/{item['id']}/image?size=full")
    assert full.headers["content-type"] == "image/jpeg"


def test_nothing_redirects(shop, new_client):
    visitor = new_client()
    item = visitor.get(PUBLIC).json()["items"][0]
    for path in (PUBLIC, f"{PUBLIC}/items/{item['id']}/image"):
        response = visitor.get(path, follow_redirects=False)
        assert response.status_code == 200
        assert not {"location", "refresh"} & set(response.headers)


def test_unpublishing_hides_page_and_images_but_not_the_preview(api, shop, new_client):
    assert publish(api, published=False).status_code == 200
    visitor = new_client()
    assert visitor.get(PUBLIC).status_code == 404
    assert visitor.get(f"{PUBLIC}/items/{shop['item']['id']}/image").status_code == 404
    assert visitor.get(f"{URL}/preview").status_code == 401
    assert len(api.get(f"{URL}/preview").json()["items"]) == 1
    image = f"{URL}/preview/items/{shop['item']['id']}/image"
    assert (visitor.get(image).status_code, api.get(image).status_code) == (401, 200)


def test_hidden_items_and_dead_links_leave_the_page(api, shop, new_client):
    visitor, item = new_client(), shop["item"]
    image = f"{PUBLIC}/items/{item['id']}/image"

    def count():
        return len(visitor.get(PUBLIC).json()["items"])

    show(api, item, visible=False)
    assert count() == 0 and visitor.get(image).status_code == 404
    show(api, item)
    assert count() == 1

    # Trocar o endereço do link vale na hora, sem mexer na página.
    path = f"/api/v1/affiliate-links/{shop['link']['id']}"
    body = {"url": "https://s.shopee.com.br/novo123", "official_confirmed": True}
    api.patch(path, json=body)
    assert visitor.get(PUBLIC).json()["items"][0]["url"].endswith("/novo123")

    api.delete(path)
    assert count() == 0 and visitor.get(image).status_code == 404
    assert "excluído" in api.get(URL).json()["items"][0]["problems"][0]
    assert put(api, item).status_code == 422  # o link excluído não pode ser escolhido de novo


def test_deleted_product_leaves_the_page_and_returns_when_restored(api, shop, new_client):
    path = f"/api/v1/products/{shop['product']['id']}"
    api.delete(path)
    assert new_client().get(PUBLIC).json()["items"] == []
    assert api.get(URL).json()["items"][0]["problems"] == ["O produto foi excluído."]
    api.post(f"{path}/restore")
    assert len(new_client().get(PUBLIC).json()["items"]) == 1


def test_image_without_valid_license_is_not_served(api, shop, new_client, db):
    db.execute(text("UPDATE media_assets SET license_expires_on = '2020-01-01'"))
    db.commit()
    visitor = new_client()
    item = visitor.get(PUBLIC).json()["items"][0]
    assert item["has_image"] is False
    assert visitor.get(f"{PUBLIC}/items/{item['id']}/image").status_code == 404
    assert "licença" in api.get(URL).json()["items"][0]["warnings"][0]
    assert put(api, shop["item"]).status_code == 422


def test_image_credit_is_shown(api, make_product, new_client):
    product = make_product()
    add_link(api, product)
    add_media(
        api,
        photo(),
        product_ids=[product["id"]],
        origin="stock_library",
        license="cc_by",
        attribution="Foto: Ana",
    )
    show(api, add(api, product))
    publish(api)
    assert new_client().get(PUBLIC).json()["items"][0]["image_credit"] == "Foto: Ana"


def test_old_or_hidden_price_is_not_shown(api, shop, new_client, db):
    show(api, shop["item"], show_price=False)
    assert new_client().get(PUBLIC).json()["items"][0]["price"] is None
    show(api, shop["item"])
    db.execute(text("UPDATE products SET values_checked_at = now() - interval '8 days'"))
    db.commit()
    item = new_client().get(PUBLIC).json()["items"][0]
    assert (item["price"], item["price_checked_at"]) == (None, None)
    assert "7 dias" in api.get(URL).json()["items"][0]["warnings"][0]


def test_texts_with_unsupported_claims_need_confirmation(api, shop):
    item = shop["item"]
    assert put(api, item, description="Testei e recomendo").status_code == 422
    assert put(api, item, description="Bateria de 90 horas").status_code == 422
    assert put(api, item, description="Bateria de 90 horas", claims_confirmed=True).is_success
    assert publish(api, title="O menor preço").status_code == 422
    assert publish(api, title="O menor preço", claims_confirmed=True).is_success


def test_references_order_removal_and_history(api, shop, make_product):
    other = make_product(name="Suporte")
    foreign = add_link(api, other, "https://s.shopee.com.br/outro1")
    foreign_media = add_media(api, photo("red"), product_ids=[other["id"]])
    item = shop["item"]
    assert put(api, item, link_id=foreign["id"]).status_code == 422
    assert put(api, item, media_id=foreign_media["id"]).status_code == 422

    second = show(api, add(api, other))
    repeated = api.post(f"{URL}/items", json={"product_id": other["id"]})
    assert repeated.status_code == 409
    order = [second["id"], item["id"]]
    assert [i["id"] for i in api.get(f"{URL}/preview").json()["items"]] == order[::-1]
    assert api.put(f"{URL}/items/order", json={"ids": order}).status_code == 200
    assert [i["id"] for i in api.get(f"{URL}/preview").json()["items"]] == order
    for wrong in ([item["id"]], [item["id"], item["id"]]):
        assert api.put(f"{URL}/items/order", json={"ids": wrong}).status_code == 409

    assert len(api.delete(f"{URL}/items/{second['id']}").json()["items"]) == 1
    assert api.get(f"/api/v1/products/{other['id']}").status_code == 200
    events = api.get("/api/v1/history").json()["items"]
    kinds = {(event["entity_type"], event["action"]) for event in events}
    assert {
        ("landing", "updated"),
        ("landing_item", "created"),
        ("landing_item", "updated"),
        ("landing_item", "deleted"),
    } <= kinds


def test_visitor_cannot_administer(shop, new_client):
    visitor = new_client()
    assert visitor.get(URL).status_code == 401
    assert publish(visitor).status_code == 401
    assert put(visitor, shop["item"]).status_code == 401
    assert visitor.delete(f"{URL}/items/{shop['item']['id']}").status_code == 401
    assert visitor.post(PUBLIC).status_code == 405


def test_database_keeps_a_single_page(api, shop, db):
    statement = (
        "INSERT INTO landing_pages (id, title, intro, published)"
        " VALUES (gen_random_uuid(), 'Outra', '', true)"
    )
    with pytest.raises(IntegrityError):
        db.execute(text(statement))


# --- página em arquivos ---


def download(api):
    response = api.get(f"{URL}/site")
    assert response.status_code == 200, response.text
    assert response.headers["content-type"] == "application/zip"
    with ZipFile(BytesIO(response.content)) as archive:
        assert archive.testzip() is None
        return {name: archive.read(name) for name in archive.namelist()}


def test_site_has_the_same_public_content_and_nothing_else(api, shop, new_client):
    # Funciona também com a página local fora do ar.
    assert publish(api, published=False).status_code == 200
    files, item = download(api), shop["item"]["id"]
    assert set(files) == {
        "_headers",
        "site.css",
        "site.js",
        "index.html",
        "404.html",
        f"oferta/{item}.html",
        f"img/{item}.webp",
        f"img/{item}-grande.jpg",
    }
    home, offer = files["index.html"].decode(), files[f"oferta/{item}.html"].decode()
    link = shop["link"]["url"]
    assert "Achados da semana" in home and f'href="oferta/{item}.html"' in home
    assert link not in home and f'href="{link}"' in offer
    assert 'rel="sponsored nofollow noopener noreferrer"' in offer
    for text_page in (home, offer):
        assert "Publicidade." in text_page and "Bateria de 20 horas." in text_page
    everything = b"".join(files.values())
    for private in ("segredo", "admin@example.com", shop["product"]["id"], shop["media"]["id"]):
        assert private.encode() not in everything
    assert b"default-src 'none'" in files["_headers"]
    assert new_client().get(f"{URL}/site").status_code == 401


def test_site_leaves_out_what_is_not_public(api, shop, make_product):
    hidden = make_product(name="Produto oculto")
    add_link(api, hidden, "https://s.shopee.com.br/outro")
    add(api, hidden)
    assert "Produto oculto" not in download(api)["index.html"].decode()
    show(api, shop["item"], visible=False)
    response = api.get(f"{URL}/site")
    assert response.status_code == 409 and "produto visível" in response.json()["detail"]


def test_site_escapes_every_text(api, make_product):
    attack = '"><script>alert(1)</script>'
    product = make_product(name=f"Fone {attack}")
    add_link(api, product)
    item = show(api, add(api, product), description=f"Texto {attack}", claims_confirmed=True)
    saved = publish(api, title=f"Loja {attack}", intro=f"Oi {attack}", claims_confirmed=True)
    assert saved.status_code == 200, saved.text
    files = download(api)
    for name in ("index.html", f"oferta/{item['id']}.html"):
        page = files[name].decode()
        assert "alert(1)" in page and "<script>" not in page
        assert page.count("<script") == 1


def test_site_carries_the_expiry_of_prices_and_images(api, shop, db):
    page = f"oferta/{shop['item']['id']}.html"
    assert download(api)[page].count(b"data-until") == 1
    db.execute(text("UPDATE media_assets SET license_expires_on = '2099-12-31'"))
    db.commit()
    assert b'data-until="2100-01-01T00:00:00-03:00"' in download(api)[page]
    db.execute(text("UPDATE products SET values_checked_at = now() - interval '8 days'"))
    db.execute(text("UPDATE media_assets SET license_expires_on = '2020-01-01'"))
    db.commit()
    files = download(api)
    assert b"data-until" not in files[page] and b"R$" not in files[page]
    assert not [name for name in files if name.startswith("img/")]


@pytest.mark.parametrize("price, shown", [("1129.90", "1.129,90"), ("5", "5,00")])
def test_site_writes_prices_in_brazilian_format(api, make_product, price, shown):
    product = make_product(price=price)
    add_link(api, product)
    show(api, add(api, product))
    assert f"R$&nbsp;{shown}" in download(api)["index.html"].decode()
