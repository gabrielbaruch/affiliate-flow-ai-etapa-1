"""Importação de CSV: prévia, validação, duplicidade e confirmação."""

import uuid
from concurrent.futures import ThreadPoolExecutor

import pytest

from tests.test_analytics import ENTRIES, URL, add, summary, totals
from tests.test_video import create, saved

HEADER = (
    "data;origem;produto;codigo_produto;video;codigo_video;"
    "visualizacoes;cliques;vendas;comissao;evidencia"
)
IMPORTS = f"{URL}/imports"


def as_csv(*lines, header=HEADER):
    return "\r\n".join([header, *lines]).encode()


def send_preview(api, raw, status=200, filename="resultados.csv"):
    response = api.post(f"{IMPORTS}/preview", files={"file": (filename, raw, "text/csv")})
    assert response.status_code == status, response.text
    return response.json()


def send_confirm(api, raw, digest, partial=False, filename="resultados.csv"):
    return api.post(
        IMPORTS,
        files={"file": (filename, raw, "text/csv")},
        data={"digest": digest, "accept_partial": str(partial).lower()},
    )


def imported(api, raw, partial=False):
    response = send_confirm(api, raw, send_preview(api, raw)["digest"], partial)
    assert response.status_code == 201, response.text
    return response.json()


def statuses(body):
    return [row["status"] for row in body["rows"]]


def messages(body):
    return [" ".join(row["messages"]) for row in body["rows"]]


def test_preview_writes_nothing_and_confirm_writes_all(api, make_product):
    product = make_product(name="Fone Bluetooth")
    raw = as_csv(
        "10/03/2026;TikTok;fone bluetooth;;;;1.500;30;;;",
        "2026-03-11;SHOPEE;;" + product["id"] + ";;;;40;2;R$ 1.234,56;Pedido 1",
        "12/03/2026;mercado livre;;;;;;;1;7.5;",
    )
    body = send_preview(api, raw)
    assert statuses(body) == ["new"] * 3
    assert totals(body["totals"]) == [1500, 70, 3, "1242.06", 3]
    assert body["rows"][0]["product_name"] == "Fone Bluetooth"
    assert summary(api)["totals"]["records"] == 0
    assert api.get(IMPORTS).json()["total"] == 0
    assert api.get("/api/v1/history", params={"product_id": product["id"]}).json()["total"] == 1

    done = send_confirm(api, raw, body["digest"]).json()
    assert (done["created_count"], done["skipped_count"]) == (3, 0)
    # O que foi gravado é exatamente o que a prévia somou.
    assert summary(api)["totals"] == body["totals"]
    listed = api.get(ENTRIES, params={"import_id": done["id"]}).json()
    assert listed["total"] == 3


def test_every_problem_is_shown_by_line(api, make_product):
    make_product(name="Fone")
    make_product(name="Repetido")
    make_product(name="Repetido")
    body = send_preview(
        api,
        as_csv(
            "31/02/2026;TikTok;;;;;1;;;;",
            "03/10/26;TikTok;;;;;1;;;;",
            "10/03/2999;TikTok;;;;;1;;;;",
            "10/03/2026;Facebook;;;;;1;;;;",
            "10/03/2026;TikTok;Inexistente;;;;1;;;;",
            "10/03/2026;TikTok;Repetido;;;;1;;;;",
            "10/03/2026;TikTok;;" + str(uuid.uuid4()) + ";;;1;;;;",
            "10/03/2026;TikTok;;;;;-5;;;;",
            "10/03/2026;TikTok;;;;;1,5;;;;",
            "10/03/2026;TikTok;;;;;muitas;;;;",
            "10/03/2026;Shopee;;;;;;;1;1.234;",
            "10/03/2026;TikTok;;;;;;;;;",
            "10/03/2026;Shopee;Fone;;;;;;1;;",
            "10/03/2026;Mercado Livre;Fone;;;;;1;;;",
            "10/03/2026;TikTok;;;;;1;;;",
            "ontem;Orkut;;;;;x;;;;",
        ),
    )
    assert statuses(body) == ["error"] * 16
    assert body["counts"] == {"new": 0, "duplicate": 0, "conflict": 0, "error": 16}
    for found, expected in zip(
        messages(body),
        [
            "não existe",
            "dia/mês/ano",
            "futuro",
            "Origem",
            "não está no cadastro",
            "há 2 com este nome",
            "código não foi encontrado",
            "não é um número inteiro",
            "não é um número inteiro",
            "não é um número inteiro",
            "não está claro",
            "ao menos um número",
            "evidência",
            "loja Shopee",
            "10 colunas",
            "Data",
        ],
        strict=True,
    ):
        assert expected in found
    assert len(body["rows"][15]["messages"]) == 3
    assert [row["line"] for row in body["rows"]] == list(range(2, 18))


def test_nothing_new_to_write(api):
    raw = as_csv("x;TikTok;;;;;1;;;;")
    assert send_confirm(api, raw, send_preview(api, raw)["digest"], True).status_code == 409


def test_partial_import_needs_explicit_consent(api):
    raw = as_csv("10/03/2026;TikTok;;;;;5;;;;", "x;TikTok;;;;;1;;;;")
    digest = send_preview(api, raw)["digest"]
    assert send_confirm(api, raw, digest).status_code == 422
    assert summary(api)["totals"]["records"] == 0
    done = send_confirm(api, raw, digest, partial=True).json()
    assert (done["created_count"], done["skipped_count"]) == (1, 1)


# --- duplicidade ---


def test_same_file_twice(api):
    raw = as_csv("10/03/2026;TikTok;;;;;5;;;;", "11/03/2026;TikTok;;;;;6;;;;")
    assert send_preview(api, raw)["already_imported_at"] is None
    imported(api, raw)
    body = send_preview(api, raw)
    assert body["already_imported_at"]
    assert statuses(body) == ["duplicate"] * 2
    assert send_confirm(api, raw, body["digest"], True).status_code == 409
    assert summary(api)["totals"]["views"] == 11


def test_repeated_and_conflicting_lines(api):
    add(api, "2026-03-10", views=5)
    body = send_preview(
        api,
        as_csv(
            "10/03/2026;TikTok;;;;;5;;;;",
            "10/03/2026;TikTok;;;;;7;;;;",
            "11/03/2026;TikTok;;;;;1;;;;Print A",
            "11/03/2026;TikTok;;;;;1;;;;PRINT  a",
            "11/03/2026;TikTok;;;;;2;;;;Print A",
            "11/03/2026;TikTok;;;;;1;;;;Print B",
        ),
    )
    assert statuses(body) == ["duplicate", "conflict", "new", "duplicate", "conflict", "new"]
    assert "um registro já gravado" in body["rows"][0]["messages"][0]
    assert "a linha 4" in body["rows"][3]["messages"][0]
    # Mesmos números com outra evidência podem ser reais: avisa, mas não decide.
    assert "Mesmos números" in body["rows"][5]["warnings"][0]


def test_deleted_record_does_not_block(api):
    entry = add(api, "2026-03-10", views=5)
    api.delete(f"{ENTRIES}/{entry['id']}")
    assert statuses(send_preview(api, as_csv("10/03/2026;TikTok;;;;;5;;;;"))) == ["new"]


# --- a confirmação vale para o que foi mostrado ---


def test_confirm_refuses_anything_not_previewed(api):
    raw = as_csv("10/03/2026;TikTok;;;;;5;;;;")
    other = as_csv("10/03/2026;TikTok;;;;;500;;;;")
    digest = send_preview(api, raw)["digest"]
    assert send_confirm(api, other, digest).status_code == 409
    assert send_confirm(api, raw, "0" * 64).status_code == 409
    assert send_confirm(api, raw, "x").status_code == 422
    assert api.post(IMPORTS, files={"file": ("a.csv", raw)}).status_code == 422
    assert summary(api)["totals"]["records"] == 0


def test_confirm_refuses_when_data_changed_after_preview(api, make_product):
    product = make_product(name="Fone")
    raw = as_csv("10/03/2026;TikTok;Fone;;;;5;;;;", "11/03/2026;TikTok;;;;;6;;;;")
    digest = send_preview(api, raw)["digest"]
    add(api, "2026-03-11", views=6)
    assert send_confirm(api, raw, digest, True).status_code == 409
    digest = send_preview(api, raw)["digest"]
    api.delete(f"/api/v1/products/{product['id']}")
    assert send_confirm(api, raw, digest, True).status_code == 409
    assert summary(api)["totals"]["records"] == 1


def test_simultaneous_confirmations_write_once(api):
    raw = as_csv(*(f"{day:02}/03/2026;TikTok;;;;;1;;;;" for day in range(1, 29)))
    digest = send_preview(api, raw)["digest"]
    with ThreadPoolExecutor(4) as pool:
        codes = sorted(
            response.status_code
            for response in pool.map(lambda _: send_confirm(api, raw, digest), range(4))
        )
    assert codes == [201, 409, 409, 409]
    assert summary(api)["totals"]["views"] == 28


# --- vínculos ---


def test_video_defines_product(api, make_product):
    phone, mug = make_product(name="Fone"), make_product(name="Caneca")
    video = create(api, phone)
    body = send_preview(
        api,
        as_csv(
            f"10/03/2026;TikTok;;;;{video['id']};5;;;;",
            f"11/03/2026;TikTok;Caneca;;;{video['id']};5;;;;",
            f"12/03/2026;TikTok;;;{video['title']};;5;;;;",
        ),
    )
    assert statuses(body) == ["new", "error", "new"]
    assert {body["rows"][i]["values"]["product_id"] for i in (0, 2)} == {phone["id"]}
    assert mug["id"] not in str(body["rows"][0]["values"])


def test_same_video_title_is_resolved_by_product_only(api, make_product):
    phone, mug = make_product(name="Fone"), make_product(name="Caneca")
    title = create(api, phone)["title"]
    second = saved(api, create(api, mug), title=title)
    body = send_preview(
        api,
        as_csv(
            f"10/03/2026;TikTok;;;{title};;5;;;;",
            f"10/03/2026;TikTok;Caneca;;{title};;5;;;;",
        ),
    )
    assert statuses(body) == ["error", "new"]
    assert body["rows"][1]["values"]["video_id"] == second["id"]


# --- arquivo ---


@pytest.mark.parametrize(
    ("raw", "message"),
    [
        (b"", "vazio"),
        (b"  \r\n ", "vazio"),
        (HEADER.encode(), "cabeçalho"),
        (b"origem;cliques\nTikTok;1", "data"),
        (b"data;origem\n10/03/2026;TikTok", "visualizacoes"),
        (b"data;origem;cliques;Cliques\n10/03/2026;TikTok;1;2", "repetidas"),
        (b"PK\x03\x04\x00\x00", "CSV de texto"),
        (b'data;origem;cliques\n10/03/2026;TikTok;"1', "linha"),
        (as_csv(*["10/03/2026;TikTok;;;;;1;;;;"] * 5001), "5000"),
        (HEADER.encode() + b"\n" + b"x" * 1024 * 1024, "1 MB"),
    ],
)
def test_unreadable_files(api, raw, message):
    body = send_preview(api, raw, status=422)
    assert message in body["detail"][0]["msg"]


def test_huge_upload_is_cut_before_reading(api):
    send_preview(api, b"x" * 3 * 1024 * 1024, status=413)


@pytest.mark.parametrize("encoding", ["utf-8", "utf-8-sig", "cp1252"])
def test_encodings_separators_and_column_names(api, make_product, encoding):
    make_product(name="Fogão")
    text = "Origem,Visualizações,DATA,Produto,Curtidas\nTikTok,5,10/03/2026,FOGAO,9\n"
    body = send_preview(api, text.encode(encoding))
    assert statuses(body) == ["new"]
    assert body["ignored_columns"] == ["Curtidas"]
    assert body["rows"][0]["values"]["views"] == 5


def test_largest_file(api):
    lines = [f"10/03/2026;TikTok;;;;;1;;;;Linha {n}" for n in range(5000)]
    done = imported(api, as_csv(*lines))
    assert done["created_count"] == 5000
    assert summary(api)["totals"]["views"] == 5000


# --- desfazer e ida e volta ---


def test_undo_removes_only_that_import(api):
    add(api, "2026-03-01", views=100)
    raw = as_csv("10/03/2026;TikTok;;;;;5;;;;", "11/03/2026;TikTok;;;;;6;;;;")
    done = imported(api, raw)
    path = f"{IMPORTS}/{done['id']}/undo"
    assert api.post(path).json()["undone_at"]
    assert api.post(path).status_code == 409
    assert api.post(f"{IMPORTS}/{uuid.uuid4()}/undo").status_code == 404
    assert summary(api)["totals"]["views"] == 100
    # Desfeita, a mesma planilha pode entrar de novo.
    assert send_preview(api, raw)["already_imported_at"] is None
    imported(api, raw)
    assert summary(api)["totals"]["views"] == 111


def test_export_can_be_imported_back(api, make_product):
    product = make_product(name="=Fone; “azul”")
    video = create(api, product)
    add(api, "2026-03-10", video_id=video["id"], views=1000, clicks=0)
    values = {"source": "shopee", "product_id": product["id"], "evidence": "-10, pedido"}
    add(api, "2026-03-11", sales=2, commission="1234.50", **values)
    add(api, "2026-03-12", "other", commission="0.05")
    before = summary(api)
    raw = api.get(f"{URL}/export").content
    assert statuses(send_preview(api, raw)) == ["duplicate"] * 3
    for item in api.get(ENTRIES).json()["items"]:
        api.delete(f"{ENTRIES}/{item['id']}")
    imported(api, raw)
    assert summary(api) == before
    assert api.get(f"{URL}/export").content == raw


def test_import_is_in_history(api):
    raw = as_csv("10/03/2026;TikTok;;;;;5;;;;")
    done = imported(api, raw)
    api.post(f"{IMPORTS}/{done['id']}/undo")
    events = api.get("/api/v1/history").json()["items"]
    found = [e["action"] for e in events if e["entity_type"] == "metric_import"]
    assert found == ["deleted", "created"]
