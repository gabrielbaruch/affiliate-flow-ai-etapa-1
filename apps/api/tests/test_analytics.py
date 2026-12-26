"""Registro manual, evidência, cálculos, filtros e exportação dos resultados."""

import csv
import io
import uuid
from datetime import timedelta
from decimal import Decimal

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from app.core.clock import today
from app.core.database import get_engine
from tests.test_video import create

URL = "/api/v1/analytics"
ENTRIES = f"{URL}/entries"


def add(api, occurred_on="2026-03-10", source="tiktok", status=201, **values):
    response = api.post(ENTRIES, json={"occurred_on": occurred_on, "source": source} | values)
    assert response.status_code == status, response.text
    return response.json()


def summary(api, **params):
    response = api.get(f"{URL}/summary", params=params)
    assert response.status_code == 200, response.text
    return response.json()


def totals(body):
    return [body[name] for name in ("views", "clicks", "sales", "commission", "records")]


def field_of(body):
    return body["detail"][0]["loc"][-1]


def test_empty_summary_has_no_numbers(api):
    body = summary(api)
    assert totals(body["totals"]) == [None, None, None, None, 0]
    assert body["series"] == body["by_product"] == body["by_video"] == body["by_source"] == []
    assert body["click_rate"] == {"value": None, "records": 0}


def test_unknown_is_not_zero(api):
    entry = add(api, views=100)
    assert (entry["clicks"], entry["sales"], entry["commission"]) == (None, None, None)
    assert totals(summary(api)["totals"]) == [100, None, None, None, 1]
    add(api, "2026-03-11", views=5, sales=0)
    assert totals(summary(api)["totals"]) == [105, None, 0, None, 2]


@pytest.mark.parametrize(
    ("change", "field"),
    [
        ({"views": -1}, "views"),
        ({"views": 1.5}, "views"),
        ({"commission": "1.234"}, "commission"),
        ({"commission": "-1"}, "commission"),
        ({"commission": "NaN"}, "commission"),
        ({"source": "facebook"}, "source"),
        ({"occurred_on": "2026-02-30"}, "occurred_on"),
        ({"occurred_on": "1999-12-31"}, "occurred_on"),
        ({"evidence": "x" * 301}, "evidence"),
        ({"likes": 10}, "likes"),
    ],
)
def test_invalid_values(api, change, field):
    payload = {"occurred_on": "2026-03-10", "source": "tiktok", "views": 1} | change
    response = api.post(ENTRIES, json=payload)
    assert response.status_code == 422
    assert field_of(response.json()) == field


def test_future_date_and_empty_record(api):
    add(api, (today() + timedelta(days=1)).isoformat(), views=1, status=422)
    add(api, today().isoformat(), views=1)
    add(api, status=422)
    add(api, evidence="Só texto", status=422)


# --- atribuição ---


@pytest.mark.parametrize("values", [{"sales": 1}, {"commission": "5.00"}])
def test_attributed_sale_needs_evidence(api, make_product, values):
    product = make_product()
    refused = add(api, source="shopee", product_id=product["id"], status=422, **values)
    assert field_of(refused) == "evidence"
    blank = {"evidence": "   "} | values
    add(api, source="shopee", product_id=product["id"], status=422, **blank)
    saved = add(api, source="shopee", product_id=product["id"], evidence="Pedido 123", **values)
    assert saved["evidence"] == "Pedido 123"


def test_sale_without_link_stays_unattributed(api, make_product):
    make_product()
    add(api, source="shopee", sales=2, commission="8.40")
    (group,) = summary(api)["by_product"]
    assert (group["id"], group["label"], group["sales"]) == (None, None, 2)
    assert summary(api)["by_video"][0]["id"] is None


def test_views_and_zero_sales_need_no_evidence(api, make_product):
    add(api, product_id=make_product()["id"], views=10, sales=0, commission="0")


def test_database_refuses_attribution_without_evidence(api, make_product):
    product = make_product()
    statement = text(
        "INSERT INTO metric_entries (id, occurred_on, source, product_id, sales, evidence_key)"
        " VALUES (gen_random_uuid(), '2026-03-10', 'shopee', :product, 1, '')"
    )
    with get_engine().connect() as connection, pytest.raises(IntegrityError) as error:
        connection.execute(statement, {"product": product["id"]})
    assert "attribution_has_evidence" in str(error.value)


def test_store_must_match_product(api, make_product):
    product = make_product()
    refused = add(api, source="mercado_livre", product_id=product["id"], clicks=1, status=422)
    assert field_of(refused) == "source"


def test_video_brings_its_own_product_and_no_other(api, make_product):
    product, other = make_product(), make_product(name="Caneca")
    video = create(api, product)
    entry = add(api, video_id=video["id"], views=10)
    assert entry["product"]["id"] == product["id"]
    wrong = add(api, video_id=video["id"], product_id=other["id"], views=10, status=422)
    assert field_of(wrong) == "video_id"


def test_unknown_or_deleted_references(api, make_product):
    product = make_product()
    entry = add(api, product_id=product["id"], views=10)
    api.delete(f"/api/v1/products/{product['id']}")
    add(api, "2026-03-11", product_id=product["id"], views=1, status=422)
    add(api, product_id=str(uuid.uuid4()), views=1, status=422)
    add(api, video_id=str(uuid.uuid4()), views=1, status=422)
    # Os números já registrados continuam valendo e editáveis.
    changed = {
        "occurred_on": "2026-03-10",
        "source": "tiktok",
        "product_id": product["id"],
        "views": 12,
    }
    assert api.put(f"{ENTRIES}/{entry['id']}", json=changed).status_code == 200
    (group,) = summary(api)["by_product"]
    assert (group["views"], group["deleted"]) == (12, True)


# --- duplicidade ---


def test_same_record_twice_is_refused(api, make_product):
    product = make_product()["id"]
    values = {"source": "shopee", "product_id": product, "evidence": "Relatório de março"}
    add(api, sales=1, **values)
    add(api, sales=1, status=409, **values)
    # Outros números não criam um segundo registro do mesmo fato.
    add(api, sales=9, status=409, **values)
    add(api, sales=9, status=409, similar_confirmed=True, **values)
    # Maiúsculas, acentos e espaços não disfarçam a repetição.
    add(api, sales=9, status=409, **values | {"evidence": "RELATORIO  de Março"})
    assert summary(api)["totals"]["sales"] == 1


def test_same_record_twice_without_product(api):
    add(api, views=10)
    add(api, views=20, status=409)


def test_same_numbers_with_other_evidence_need_confirmation(api, make_product):
    values = {"source": "shopee", "product_id": make_product()["id"], "sales": 1}
    add(api, evidence="Pedido 1", **values)
    asked = add(api, evidence="Pedido 2", status=422, **values)
    assert field_of(asked) == "similar_confirmed"
    add(api, evidence="Pedido 2", similar_confirmed=True, **values)
    assert summary(api)["totals"]["sales"] == 2


def test_edit_cannot_collide(api):
    add(api, views=10)
    second = add(api, "2026-03-11", views=20)
    moved = {"occurred_on": "2026-03-10", "source": "tiktok", "views": 20}
    assert api.put(f"{ENTRIES}/{second['id']}", json=moved).status_code == 409
    assert api.get(f"{ENTRIES}/{second['id']}").json()["occurred_on"] == "2026-03-11"


# --- edição, exclusão e histórico ---


def test_edit_delete_restore_and_history(api, make_product):
    product = make_product()["id"]
    entry = add(api, product_id=product, views=10)
    path = f"{ENTRIES}/{entry['id']}"
    changed = {"occurred_on": "2026-03-10", "source": "tiktok", "product_id": product, "views": 15}
    assert api.put(path, json=changed).json()["views"] == 15
    assert api.put(path, json=changed).status_code == 200

    assert api.delete(path).status_code == 204
    assert api.delete(path).status_code == 404
    assert api.put(path, json=changed).status_code == 404
    assert summary(api)["totals"]["records"] == 0
    assert api.get(ENTRIES).json()["total"] == 0
    assert api.get(ENTRIES, params={"deleted": True}).json()["total"] == 1

    # O lugar ficou livre; restaurar criaria uma repetição.
    again = add(api, product_id=product, views=99)
    assert api.post(f"{path}/restore").status_code == 409
    api.delete(f"{ENTRIES}/{again['id']}")
    assert api.post(f"{path}/restore").json()["views"] == 15
    assert api.post(f"{path}/restore").status_code == 409

    events = api.get("/api/v1/history", params={"product_id": product}).json()["items"]
    metric = [e for e in events if e["entity_type"] == "metric" and e["entity_id"] == entry["id"]]
    assert [e["action"] for e in metric] == ["restored", "deleted", "updated", "created"]
    assert metric[2]["changes"] == {"views": {"from": "10", "to": "15"}}


def test_suspicious_numbers_only_warn(api):
    entry = add(api, views=1, clicks=5, sales=9)
    assert len(entry["warnings"]) == 2


# --- cálculos ---


def test_totals_groups_and_series_agree(api, make_product):
    phone, mug = make_product(name="Fone"), make_product(name="Caneca")
    video = create(api, phone)
    add(api, "2026-03-01", video_id=video["id"], views=1000, clicks=50)
    add(api, "2026-03-02", "instagram", product_id=mug["id"], views=333, clicks=7)
    shop = {"source": "shopee", "evidence": "Relatório"}
    add(api, "2026-03-02", product_id=phone["id"], clicks=40, sales=3, commission="10.10", **shop)
    add(api, "2026-03-05", product_id=mug["id"], sales=1, commission="0.20", **shop)
    add(api, "2026-03-05", "other", sales=2, commission="0.10")
    body = summary(api)
    assert totals(body["totals"]) == [1333, 97, 6, "10.40", 5]

    for part in ("series", "by_product", "by_video", "by_source"):
        for metric in ("views", "clicks", "sales", "commission", "records"):
            total = sum(Decimal(row[metric] or 0) for row in body[part])
            assert total == Decimal(body["totals"][metric]), (part, metric)

    by_label = {row["label"]: totals(row) for row in body["by_product"]}
    assert by_label == {
        "Fone": [1000, 90, 3, "10.10", 2],
        "Caneca": [333, 7, 1, "0.20", 2],
        None: [None, None, 2, "0.10", 1],
    }
    assert body["grain"] == "day"
    assert [row["start"] for row in body["series"]] == [f"2026-03-0{day}" for day in range(1, 6)]
    # Dia sem registro é "sem dado", não zero.
    assert totals(body["series"][2]) == [None, None, None, None, 0]


def test_rates_use_only_records_with_both_numbers(api):
    add(api, "2026-03-01", views=1000, clicks=25)
    # Visualizações sem cliques e cliques sem visualizações não entram na taxa de cliques.
    add(api, "2026-03-02", views=9000)
    add(api, "2026-03-03", "shopee", clicks=300, sales=2, commission="7.00")
    add(api, "2026-03-04", "shopee", sales=50)
    body = summary(api)
    assert body["click_rate"] == {"value": "2.50", "records": 1}
    assert body["sale_rate"] == {"value": "0.67", "records": 1}
    assert body["commission_per_sale"] == {"value": "3.50", "records": 1}


def test_rate_over_zero_is_unknown(api):
    add(api, views=0, clicks=0)
    assert summary(api)["click_rate"] == {"value": None, "records": 1}


def test_money_is_exact(api):
    for day in range(1, 31):
        add(api, f"2026-04-{day:02}", "shopee", commission="0.10")
    add(api, "2026-05-01", "shopee", commission="9999999999.99")
    assert summary(api)["totals"]["commission"] == "10000000002.99"


@pytest.mark.parametrize(
    ("start", "end", "grain", "size"),
    [
        ("2026-01-01", "2026-01-31", "day", 31),
        ("2026-01-01", "2026-02-01", "week", 5),
        ("2025-01-01", "2025-12-31", "month", 12),
        ("2020-01-01", "2025-12-31", "year", 6),
    ],
)
def test_series_covers_the_period_without_gaps(api, start, end, grain, size):
    add(api, start, views=1)
    add(api, end, views=2)
    body = summary(api, start=start, end=end)
    series = body["series"]
    assert (body["grain"], len(series)) == (grain, size)
    assert (series[0]["start"], series[-1]["end"]) == (start, end)
    assert sum(row["views"] or 0 for row in series) == 3


# --- filtros ---


@pytest.fixture
def scenario(api, make_product):
    phone = make_product(name="Fone")
    mug = make_product(
        name="Caneca",
        platform="mercado_livre",
        product_url="https://produto.mercadolivre.com.br/MLB-123456-caneca-_JM",
    )
    video = create(api, phone)
    add(api, "2026-03-01", video_id=video["id"], views=1)
    add(api, "2026-03-02", "instagram", product_id=phone["id"], views=2)
    add(api, "2026-03-03", product_id=mug["id"], views=4)
    add(api, "2026-03-04", views=8)
    return {"phone": phone["id"], "mug": mug["id"], "video": video["id"]}


@pytest.mark.parametrize(
    ("params", "views"),
    [
        ({}, 15),
        ({"start": "2026-03-02"}, 14),
        ({"end": "2026-03-02"}, 3),
        ({"start": "2026-03-02", "end": "2026-03-03"}, 6),
        ({"product_id": "phone"}, 3),
        ({"video_id": "video"}, 1),
        ({"source": "tiktok"}, 13),
        ({"platform": "shopee"}, 3),
        ({"platform": "mercado_livre"}, 4),
        ({"product_id": "phone", "source": "instagram"}, 2),
        ({"product_id": "mug", "video_id": "video"}, None),
    ],
)
def test_filters_agree_everywhere(api, scenario, params, views):
    params = {name: scenario.get(value, value) for name, value in params.items()}
    body = summary(api, **params)
    assert body["totals"]["views"] == views
    listed = api.get(ENTRIES, params=params).json()
    assert listed["total"] == body["totals"]["records"]
    assert sum(item["views"] for item in listed["items"]) == (views or 0)
    exported = read_export(api, **params)
    assert sum(int(row["visualizacoes"]) for row in exported) == (views or 0)


def test_invalid_filters(api):
    for params in (
        {"start": "2026-03-02", "end": "2026-03-01"},
        {"start": "ontem"},
        {"source": "x"},
        {"product_id": "x"},
    ):
        for path in ("summary", "entries", "export"):
            assert api.get(f"{URL}/{path}", params=params).status_code == 422


def test_options_only_offer_what_has_records(api, scenario, make_product):
    make_product(name="Sem registros")
    body = api.get(f"{URL}/options").json()
    assert [item["name"] for item in body["products"]] == ["Caneca", "Fone"]
    assert [item["id"] for item in body["videos"]] == [scenario["video"]]


# --- exportação ---


def read_export(api, **params):
    response = api.get(f"{URL}/export", params=params)
    assert response.status_code == 200, response.text
    assert response.headers["content-type"] == "text/csv; charset=utf-8"
    assert response.content.startswith(b"\xef\xbb\xbf")
    return list(csv.DictReader(io.StringIO(response.content.decode("utf-8-sig")), delimiter=";"))


def test_export_keeps_blank_and_zero_apart(api, make_product):
    product = make_product(name="Fone; “azul”")
    add(
        api,
        source="shopee",
        product_id=product["id"],
        sales=0,
        clicks=1234,
        commission="1234.50",
        evidence="Relatório",
    )
    (row,) = read_export(api)
    assert row == {
        "data": "10/03/2026",
        "origem": "Shopee",
        "produto": "Fone; “azul”",
        "codigo_produto": product["id"],
        "video": "",
        "codigo_video": "",
        "visualizacoes": "",
        "cliques": "1234",
        "vendas": "0",
        "comissao": "1234,50",
        "evidencia": "Relatório",
    }


def test_export_disarms_spreadsheet_formulas(api):
    add(api, views=1, evidence='=HYPERLINK("http://evil.example")')
    assert read_export(api)[0]["evidencia"].startswith("'=")


def test_template_has_no_sample_numbers(api):
    response = api.get(f"{URL}/template")
    assert response.content.decode("utf-8-sig").count("\n") == 1


# --- permissões ---


def test_requires_login_and_known_origin(api, new_client):
    entry = add(api, views=1)
    stranger = new_client()
    path = f"{ENTRIES}/{entry['id']}"
    for method, target in (
        ("GET", f"{URL}/summary"),
        ("GET", f"{URL}/options"),
        ("GET", f"{URL}/export"),
        ("GET", f"{URL}/template"),
        ("GET", ENTRIES),
        ("POST", ENTRIES),
        ("GET", path),
        ("PUT", path),
        ("DELETE", path),
        ("POST", f"{path}/restore"),
        ("GET", f"{URL}/imports"),
        ("POST", f"{URL}/imports"),
        ("POST", f"{URL}/imports/preview"),
        ("POST", f"{URL}/imports/{uuid.uuid4()}/undo"),
    ):
        assert stranger.request(method, target).status_code == 401, (method, target)
    assert api.delete(path, headers={"Origin": "http://evil.example"}).status_code == 403
    assert summary(api)["totals"]["views"] == 1
