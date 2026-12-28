"""Importação de endereços e de CSV: reconhecimento, prévia, fila e cadastro."""

import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import text

from app.core.clock import today

URL = "/api/v1/imports"
ITEMS = f"{URL}/items"
SHOPEE = "https://shopee.com.br/Fone-i.123.456?sp_atk=abc"
LIVRE = "https://produto.mercadolivre.com.br/MLB-123456-suporte-_JM"
LINK = "https://s.shopee.com.br/ABCD1234"
MELI = "https://meli.la/abc123"
HEADER = (
    "url_original;url_afiliado;plataforma;nome;descricao;preco;imagem;categoria;"
    "vendedor;avaliacao;comissao;verificado_em"
)


def as_csv(*lines, header=HEADER):
    return "\r\n".join([header, *lines]).encode()


def body(content):
    if isinstance(content, bytes):
        return {"files": {"file": ("produtos.csv", content, "text/csv")}}
    return {"files": {"text": (None, content)}}


def preview(api, content, status=200):
    response = api.post(f"{URL}/preview", **body(content))
    assert response.status_code == status, response.text
    return response.json()


def confirm(api, content, digest, partial=False):
    data = {"digest": digest, "accept_partial": str(partial).lower()}
    return api.post(URL, **body(content), data=data)


def imported(api, content, partial=False):
    response = confirm(api, content, preview(api, content)["digest"], partial)
    assert response.status_code == 201, response.text
    batch = response.json()
    items = api.get(ITEMS, params={"batch_id": batch["id"], "page_size": 100}).json()["items"]
    return batch, items


def complete(api, item, status=200, **data):
    response = api.post(f"{ITEMS}/{item['id']}/complete", json=data)
    assert response.status_code == status, response.text
    return response.json()


def patch(api, item, status=200, **data):
    response = api.patch(f"{ITEMS}/{item['id']}", json=data)
    assert response.status_code == status, response.text
    return response.json()


def statuses(result):
    return [row["status"] for row in result["rows"]]


# --- endereços colados ---


def test_platform_type_and_identifier_come_from_the_url(api):
    shared = f"Olha que achado! {MELI}, corre"
    result = preview(api, "\n".join([SHOPEE, "", LIVRE, LINK, shared]))
    found = [
        (r["line"], r["platform"], r["external_id"], r["product_url"], r["affiliate_url"])
        for r in result["rows"]
    ]
    assert found == [
        (1, "shopee", "123.456", SHOPEE, None),
        (3, "mercado_livre", "MLB123456", LIVRE, None),
        (4, "shopee", None, None, LINK),
        (5, "mercado_livre", None, None, MELI),
    ]
    assert statuses(result) == ["new"] * 4
    # Nada do anúncio é adivinhado: tudo aparece como pendente.
    assert result["rows"][0]["pending"] == [
        "name",
        "description",
        "price",
        "image_url",
        "category",
        "seller",
        "rating",
        "commission_percent",
        "affiliate_url",
    ]
    assert api.get(ITEMS).json()["total"] == 0


@pytest.mark.parametrize(
    ("url", "reason"),
    [
        ("https://www.amazon.com.br/dp/B0", "Só são aceitos endereços da Shopee"),
        ("https://shopee.com.br.evil.example/x-i.1.2", "Só são aceitos endereços"),
        ("https://evilshopee.com.br/x-i.1.2", "Só são aceitos endereços"),
        ("https://shopee.com.br/cart", "não é página de produto"),
        ("https://www.mercadolivre.com.br/ofertas", "não é página de produto"),
        ("http://evil.example/x-i.1.2", "https://"),
        ("https://br.shp.ee/abc123", "copie o endereço completo"),
        ("https://user@shopee.com.br/x-i.1.2", "URL inválida"),
        ("https://shopee.com.br:8443/x-i.1.2", "URL inválida"),
        ("javascript:alert(1)", "https://"),
        ("fone bluetooth", "espaços ou caracteres"),
    ],
)
def test_unknown_addresses_are_refused_with_the_reason(api, url, reason):
    row = preview(api, url)["rows"][0]
    assert row["status"] == "error"
    assert reason in row["messages"][0]


def test_repeated_addresses(api, make_product):
    make_product(name="Fone antigo", product_url="https://shopee.com.br/outro-nome-i.123.456")
    link = {"url": LINK, "official_confirmed": True}
    product = make_product(name="Com link")
    api.post(f"/api/v1/products/{product['id']}/affiliate-links", json=link)
    imported(api, "https://shopee.com.br/x-i.7.7")
    result = preview(
        api, "\n".join([SHOPEE, LINK, "https://shopee.com.br/product/7/7", LIVRE, LIVRE])
    )
    assert statuses(result) == ["duplicate"] * 3 + ["new", "duplicate"]
    reasons = [" ".join(row["messages"]) for row in result["rows"]]
    assert "Já cadastrado: Fone antigo" in reasons[0]
    assert "cadastrado em: Com link" in reasons[1]
    assert "na fila" in reasons[2]
    assert "igual à linha 4" in reasons[4]


def test_deleted_product_is_only_a_warning(api, make_product):
    product = make_product(product_url=SHOPEE)
    api.delete(f"/api/v1/products/{product['id']}")
    row = preview(api, SHOPEE)["rows"][0]
    assert row["status"] == "new"
    assert "excluído" in row["warnings"][0]


# --- confirmação ---


def test_confirm_writes_what_was_seen(api):
    content = f"{SHOPEE}\nerrado"
    digest = preview(api, content)["digest"]
    refused = confirm(api, content, digest)
    assert refused.status_code == 422
    assert "ficarão de fora" in refused.text
    assert confirm(api, content, "0" * 64, partial=True).status_code == 409
    done = confirm(api, content, digest, partial=True).json()
    assert (done["source"], done["created_count"], done["skipped_count"]) == ("urls", 1, 1)
    # A mesma prévia não vale mais: o endereço agora está na fila.
    assert confirm(api, content, digest, partial=True).status_code == 409
    event = api.get("/api/v1/history").json()["items"][0]
    assert (event["entity_type"], event["action"]) == ("product_import", "created")


def test_simultaneous_confirmations_write_once(api):
    digest = preview(api, SHOPEE)["digest"]
    with ThreadPoolExecutor(4) as pool:
        codes = list(pool.map(lambda _: confirm(api, SHOPEE, digest).status_code, range(4)))
    assert sorted(codes) == [201, 409, 409, 409]
    assert api.get(ITEMS).json()["total"] == 1


@pytest.mark.parametrize("payload", [{}, {"files": {"text": (None, " \n ")}}])
def test_something_must_be_sent(api, payload):
    assert api.post(f"{URL}/preview", **payload).status_code == 422


def test_limits(api):
    many = "\n".join(f"https://shopee.com.br/x-i.1.{n}" for n in range(1001))
    assert "1000" in str(preview(api, many, 422))
    assert "1 MB" in str(preview(api, HEADER.encode() + b"\n" + b"x" * 1024 * 1024, 422))


# --- CSV ---


def test_template_has_only_the_header(api):
    response = api.get(f"{URL}/template")
    assert response.content.decode("utf-8-sig").strip() == HEADER
    assert "só tem o cabeçalho" in str(preview(api, response.content, 422))


def test_csv_becomes_product_with_origin_and_date(api):
    category = api.post("/api/v1/categories", json={"name": "Áudio"}).json()
    line = (
        f"{SHOPEE};{LINK};Shopee;Fone;Som estéreo;R$ 1.234,56;https://cf.example/a.jpg;"
        "audio;Loja X;4,8;12,5%;10/03/2026"
    )
    _, [item] = imported(api, as_csv(line))
    assert item["pending"] == []
    assert item["ready"] is True
    assert "official_confirmed" in str(complete(api, item, 422))
    assert api.get("/api/v1/products").json()["total"] == 0

    done = complete(api, item, official_confirmed=True)
    assert (done["status"], done["ready"]) == ("completed", False)
    product = api.get(f"/api/v1/products/{done['product']['id']}").json()
    expected = {
        "name": "Fone",
        "description": "Som estéreo",
        "price": "1234.56",
        "image_url": "https://cf.example/a.jpg",
        "seller": "Loja X",
        "rating": "4.80",
        "commission_percent": "12.50",
        "platform": "shopee",
        "external_id": "123.456",
        "pending": [],
    }
    assert {field: product[field] for field in expected} == expected
    assert product["category"]["id"] == category["id"]
    assert [link["url"] for link in product["links"]] == [LINK]
    assert product["field_checks"]["price"] == {
        "source": "csv",
        "checked_at": "2026-03-10T12:00:00-03:00",
    }
    assert product["values_checked_at"].startswith("2026-03-10T15:00")
    # A imagem do anúncio é só um endereço: nada entra na biblioteca de mídia.
    assert product["media"] == []
    complete(api, item, 409, official_confirmed=True)


def test_unknown_data_stays_pending(api):
    row = preview(api, as_csv(f"{LIVRE};;;Suporte;;;;Inexistente;;;;"))["rows"][0]
    assert row["status"] == "new"
    assert "não existe e ficará pendente" in row["warnings"][0]
    _, [item] = imported(api, as_csv(f"{LIVRE};;;Suporte;;;;Inexistente;;;;"))
    assert {"price", "category", "seller", "rating"} <= set(item["pending"])
    assert item["ready"] is False
    assert "Pendente de preenchimento: Preço" in str(complete(api, item, 422))

    item = patch(api, item, price="59.90")
    assert item["ready"] is True
    product_id = complete(api, item)["product"]["id"]
    product = api.get(f"/api/v1/products/{product_id}").json()
    assert (product["seller"], product["rating"], product["commission_percent"]) == (None,) * 3
    assert {"seller", "rating", "commission_percent", "affiliate_url"} <= set(product["pending"])
    checks = product["field_checks"]
    assert {field: check["source"] for field, check in checks.items()} == {
        "name": "csv",
        "price": "manual",
    }


@pytest.mark.parametrize(
    ("line", "reason"),
    [
        (";;;Sem endereço;;;;;;;;", "Falta o endereço"),
        (f"{SHOPEE};{MELI};;;;;;;;;;", "não combinam"),
        (f"{SHOPEE};;Mercado Livre;;;;;;;;;", "não combinam"),
        (f"{SHOPEE};;Amazon;;;;;;;;;", "Shopee ou Mercado Livre"),
        (f"{LINK};{LINK};;;;;;;;;;", "endereço do anúncio"),
        (f"{SHOPEE};{LIVRE};;;;;;;;;;", "não um link de afiliado"),
        (f"{SHOPEE};;;;;1.234;;;;;;", "Preço: “1.234” não está claro"),
        (f"{SHOPEE};;;;;0;;;;;;", "Preço: precisa ser maior que zero"),
        (f"{SHOPEE};;;;;;;;;5,1;;", "Avaliação: valor grande demais"),
        (f"{SHOPEE};;;;;;;;;;101;", "Comissão: valor grande demais"),
        (f"{SHOPEE};;;;;;http://x.example/a.jpg;;;;;", "Imagem: A URL precisa começar"),
        (f"{SHOPEE};;;;;;;;;;;31/02/2026", "não existe"),
        (f"{SHOPEE};;;;;;;;;;;01/01/2999", "no futuro"),
        (f"{SHOPEE};;", "colunas"),
    ],
)
def test_csv_problems_are_explained(api, line, reason):
    row = preview(api, as_csv(line))["rows"][0]
    assert row["status"] == "error"
    assert reason in " ".join(row["messages"])


def test_csv_needs_an_address_column(api):
    assert "url_original" in str(preview(api, as_csv("Fone;10", header="nome;preco"), 422))


def test_csv_for_existing_product_only_adds_the_link(api, make_product):
    product = make_product(product_url=SHOPEE, price="100")
    content = as_csv(f"{SHOPEE};{LINK};;Outro nome;;5;;;;;;")
    row = preview(api, content)["rows"][0]
    assert row["product_name"] == product["name"]
    assert "só o link" in row["warnings"][0]
    _, [item] = imported(api, content)
    assert item["ready"] is True
    complete(api, item, official_confirmed=True)
    after = api.get(f"/api/v1/products/{product['id']}").json()
    assert (after["name"], after["price"]) == (product["name"], "100.00")
    assert [link["url"] for link in after["links"]] == [LINK]


# --- fila ---


def test_short_link_is_associated_by_the_user(api, make_product):
    product = make_product()
    other = make_product(platform="mercado_livre", product_url=LIVRE)
    _, [item] = imported(api, LINK)
    assert "product_url" in item["pending"]
    complete(api, item, 422, official_confirmed=True)
    wrong = complete(api, item, 422, official_confirmed=True, product_id=other["id"])
    assert "outra plataforma" in str(wrong)
    complete(api, item, 404, official_confirmed=True, product_id=str(uuid.uuid4()))
    done = complete(api, item, official_confirmed=True, product_id=product["id"])
    assert done["product"]["id"] == product["id"]
    links = api.get(f"/api/v1/products/{product['id']}").json()["links"]
    assert [link["url"] for link in links] == [LINK]


def test_short_link_can_receive_the_product_page(api):
    _, [item] = imported(api, LINK)
    assert "product_url" in str(patch(api, item, 422, product_url=LIVRE))
    item = patch(api, item, product_url=SHOPEE, name="Fone", price="10")
    assert (item["external_id"], item["ready"]) == ("123.456", True)
    assert complete(api, item, official_confirmed=True)["product"]["name"] == "Fone"


def test_partial_data_is_saved_and_can_be_cleared(api):
    _, [item] = imported(api, as_csv(f"{SHOPEE};;;Fone;;10;;;Loja;;;"))
    item = patch(api, item, seller="", rating="4.5")
    assert (item["seller"], item["rating"]) == (None, "4.50")
    assert "seller" not in item["field_checks"]
    assert item["field_checks"]["rating"]["source"] == "manual"
    assert item["field_checks"]["price"]["source"] == "csv"
    patch(api, item, 422, price="0")
    patch(api, item, 422, category_id=str(uuid.uuid4()))
    patch(api, item, 422, product_url=None)
    patch(api, item, 422, platform="mercado_livre")


def test_queue_does_not_accept_the_same_product_twice(api):
    imported(api, SHOPEE)
    _, [item] = imported(api, "https://shopee.com.br/x-i.9.9")
    assert "já está na fila" in str(patch(api, item, 409, product_url=SHOPEE))


def test_product_and_link_are_created_together_or_not_at_all(api, make_product):
    _, [item] = imported(api, as_csv(f"{SHOPEE};{LINK};;Fone;;10;;;;;;"))
    product = make_product()
    api.post(
        f"/api/v1/products/{product['id']}/affiliate-links",
        json={"url": LINK, "official_confirmed": True},
    )
    assert "Este link já está cadastrado" in str(complete(api, item, 409, official_confirmed=True))
    assert api.get("/api/v1/products").json()["total"] == 1
    assert api.get(f"{ITEMS}/{item['id']}").json()["status"] == "pending"


def test_simultaneous_completions_create_one_product(api):
    _, [item] = imported(api, as_csv(f"{SHOPEE};;;Fone;;10;;;;;;"))
    path = f"{ITEMS}/{item['id']}/complete"
    with ThreadPoolExecutor(4) as pool:
        codes = list(pool.map(lambda _: api.post(path, json={}).status_code, range(4)))
    assert sorted(codes) == [200, 409, 409, 409]
    assert api.get("/api/v1/products").json()["total"] == 1


def test_complete_ready_registers_only_what_is_ready(api, make_product, monkeypatch):
    lines = [f"https://shopee.com.br/x-i.1.{n};;;Produto {n};;10;;;;;;" for n in range(3)]
    lines.append(f"https://shopee.com.br/x-i.2.1;{LINK};;Com link;;10;;;;;;")
    lines.append("https://shopee.com.br/x-i.3.1;;;Sem preço;;;;;;;;")
    imported(api, as_csv(*lines))
    # O mesmo anúncio foi cadastrado à mão enquanto o item esperava.
    make_product(product_url="https://shopee.com.br/x-i.1.0")
    monkeypatch.setattr("app.modules.imports.service.READY_LIMIT", 1)
    ready = {"ready": True}
    assert api.get(ITEMS, params=ready).json()["total"] == 4

    first = api.post(f"{ITEMS}/complete-ready", json={}).json()
    assert (first["completed"], first["remaining"]) == (1, 1)
    assert [(f["label"], "já está cadastrado" in f["message"]) for f in first["failures"]] == [
        ("Produto 0", True)
    ]
    second = api.post(f"{ITEMS}/complete-ready", json={}).json()
    assert (second["completed"], second["remaining"]) == (1, 0)
    # O link só entra depois da confirmação.
    assert api.get(ITEMS, params=ready).json()["total"] == 2
    third = api.post(f"{ITEMS}/complete-ready", json={"official_confirmed": True}).json()
    assert third["completed"] == 1
    assert api.get("/api/v1/products").json()["total"] == 4


def test_discard_and_reopen(api):
    _, [item] = imported(api, SHOPEE)
    path = f"{ITEMS}/{item['id']}"
    assert api.post(f"{path}/discard").json()["status"] == "discarded"
    assert api.post(f"{path}/discard").status_code == 409
    patch(api, item, 409, name="Fone")
    imported(api, SHOPEE)
    assert "já está na fila" in api.post(f"{path}/reopen").text


def test_undo_keeps_products_already_created(api):
    batch, items = imported(
        api, as_csv(f"{SHOPEE};;;Fone;;10;;;;;;", f"{LIVRE};;;Suporte;;10;;;;;;")
    )
    complete(api, items[0])
    undone = api.post(f"{URL}/{batch['id']}/undo").json()
    assert undone["undone_at"]
    assert api.post(f"{URL}/{batch['id']}/undo").status_code == 409
    assert api.get(ITEMS, params={"status": "pending"}).json()["total"] == 0
    assert api.get("/api/v1/products").json()["total"] == 1
    assert preview(api, LIVRE)["rows"][0]["status"] == "new"


# --- dados do anúncio no produto ---


def test_product_form_records_origin_and_pending_data(api, make_product, db):
    product = make_product(commission_percent=None, seller=" ", rating="4.9")
    assert product["seller"] is None
    assert {"description", "seller", "commission_percent"} <= set(product["pending"])
    assert set(product["field_checks"]) == {"name", "price", "rating"}
    path = f"/api/v1/products/{product['id']}"

    changed = api.patch(path, json={"seller": "Loja Y", "rating": None}).json()
    assert changed["field_checks"]["seller"]["source"] == "manual"
    assert "rating" not in changed["field_checks"]
    assert changed["field_checks"]["price"] == product["field_checks"]["price"]
    assert [p["name"] for p in api.get("/api/v1/products?q=loja y").json()["items"]] == [
        "Fone Bluetooth"
    ]
    for bad in ({"rating": "5.1"}, {"image_url": "javascript:x"}, {"seller": "x" * 201}):
        assert api.patch(path, json=bad).status_code == 422

    # Produto cadastrado antes desta etapa: sem registro de origem, e nada é inventado.
    db.execute(text("UPDATE products SET field_checks = '{}'"))
    db.commit()
    assert api.get(path).json()["field_checks"] == {}
    confirmed = api.post(f"{path}/confirm-values").json()
    assert set(confirmed["field_checks"]) == {"price"}
    moment = datetime.fromisoformat(confirmed["field_checks"]["price"]["checked_at"])
    assert datetime.now(UTC) - moment < timedelta(minutes=1)


def test_verification_today_is_not_in_the_future(api):
    _, [item] = imported(api, as_csv(f"{SHOPEE};;;Fone;;10;;;;;;{today():%d/%m/%Y}"))
    moment = datetime.fromisoformat(item["field_checks"]["price"]["checked_at"])
    assert moment <= datetime.now(UTC)


def test_import_never_opens_the_address(api, monkeypatch):
    def refuse(*args, **kwargs):
        raise AssertionError("A importação tentou resolver um endereço.")

    content = as_csv(f"{SHOPEE};{LINK};;Fone;;10;https://cf.example/a.jpg;;;;;")
    monkeypatch.setattr("socket.getaddrinfo", refuse)
    preview(api, content)
