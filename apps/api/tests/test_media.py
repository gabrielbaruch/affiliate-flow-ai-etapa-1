from io import BytesIO
from pathlib import Path

import pytest
from PIL import Image

from tests.samples import clip, tone

URL = "/api/v1/media"
FORM = {
    "title": "Foto do produto",
    "origin": "own",
    "license": "own_rights",
    "rights_confirmed": "true",
}
MP4 = clip()
SAMPLES = {
    "mp4": (MP4, "video", "video/mp4"),
    "mov": (clip("mov"), "video", "video/quicktime"),
    "webm": (clip("webm", codec=("-c:v", "libvpx")), "video", "video/webm"),
    "mp3": (tone("mp3"), "audio", "audio/mpeg"),
    "wav": (tone("wav"), "audio", "audio/wav"),
    "m4a": (tone("m4a"), "audio", "audio/mp4"),
}


def picture(image_format="JPEG", size=(800, 600), **options):
    buffer = BytesIO()
    Image.new("RGB", size, "teal").save(buffer, image_format, **options)
    return buffer.getvalue()


def upload(api, raw=None, **overrides):
    form = {key: value for key, value in (FORM | overrides).items() if value is not None}
    return api.post(URL, data=form, files={"file": ("arquivo.bin", raw or picture())})


def metadata(media, **overrides):
    fields = (
        "title",
        "origin",
        "source_url",
        "license",
        "license_note",
        "attribution",
        "license_expires_on",
    )
    values = {field: media[field] for field in fields}
    return values | {"product_ids": [p["id"] for p in media["products"]]} | overrides


@pytest.mark.parametrize("image_format", ["JPEG", "PNG", "WEBP"])
def test_image_upload_read_delete_restore(api, make_product, image_format):
    product = make_product()
    created = upload(api, picture(image_format), product_ids=[product["id"]])
    assert created.status_code == 201, created.text
    media = created.json()
    assert (media["kind"], media["width"], media["height"]) == ("image", 800, 600)
    assert media["products"] == [{"id": product["id"], "name": product["name"]}]

    path = f"{URL}/{media['id']}"
    full = api.get(f"{path}/file")
    assert full.headers["content-type"] == f"image/{image_format.lower()}"
    assert full.headers["x-content-type-options"] == "nosniff"
    assert Image.open(BytesIO(full.content)).size == (800, 600)
    thumb = api.get(f"{path}/file", params={"size": "thumb"})
    assert max(Image.open(BytesIO(thumb.content)).size) == 320
    product_path = f"/api/v1/products/{product['id']}"
    assert api.get(product_path).json()["media"][0]["id"] == media["id"]

    assert api.delete(path).status_code == 204
    assert api.delete(path).status_code == 404
    assert api.get(f"{path}/file").status_code == 404
    assert api.get(product_path).json()["media"] == []
    assert api.get(URL).json()["total"] == 0
    assert api.get(URL, params={"deleted": True}).json()["total"] == 1
    assert api.post(f"{path}/restore").status_code == 200
    assert api.post(f"{path}/restore").status_code == 409
    assert api.get(product_path).json()["media"][0]["id"] == media["id"]


@pytest.mark.parametrize("name", SAMPLES)
def test_audio_and_video_are_detected_by_content(api, name):
    raw, kind, content_type = SAMPLES[name]
    media = upload(api, raw).json()
    assert (media["kind"], media["content_type"]) == (kind, content_type)
    assert media["size_bytes"] == len(raw)
    assert abs(media["duration_ms"] - 2000) <= 60
    response = api.get(f"{URL}/{media['id']}/file")
    assert response.content == raw
    assert response.headers["content-type"] == content_type
    thumb = api.get(f"{URL}/{media['id']}/file", params={"size": "thumb"})
    if kind == "video":
        assert (media["width"], media["height"]) == (320, 240)
        assert Image.open(BytesIO(thumb.content)).size == (320, 240)
    else:
        assert thumb.status_code == 404


def test_video_is_served_in_ranges(api):
    path = f"{URL}/{upload(api, MP4).json()['id']}/file"

    def get(value):
        return api.get(path, headers={"Range": value})

    part = get("bytes=10-19")
    assert part.status_code == 206
    assert part.content == MP4[10:20]
    assert part.headers["content-range"] == f"bytes 10-19/{len(MP4)}"
    assert get("bytes=100-").content == MP4[100:]
    assert get("bytes=0-9999999").content == MP4
    assert get(f"bytes={len(MP4)}-").status_code == 416
    assert get("bytes=9-3").status_code == 416
    assert get("lixo").status_code == 200


def test_metadata_and_appended_content_are_removed_from_images(api):
    exif = Image.Exif()
    exif[0x010E] = "segredo-exif"
    raw = picture(exif=exif) + b"<script>alert(1)</script>"
    assert b"segredo-exif" in raw
    stored = api.get(f"{URL}/{upload(api, raw).json()['id']}/file").content
    assert b"segredo-exif" not in stored
    assert b"<script>" not in stored


@pytest.mark.parametrize(
    "overrides",
    [
        {"rights_confirmed": None},
        {"rights_confirmed": "false"},
        {"origin": None},
        {"origin": "google"},
        {"license": None},
        {"license": "cc_by_nc"},
        {"license": "cc_by"},
        {"title": ""},
        {"source_url": "javascript:alert(1)"},
        {"license_expires_on": "2020-01-01"},
        {"license_expires_on": "amanha"},
        {"product_ids": ["7d1f0c56-0000-4000-8000-000000000000"]},
    ],
)
def test_origin_and_license_are_validated(api, overrides):
    assert upload(api, **overrides).status_code == 422
    assert api.get(URL).json()["total"] == 0


def test_invalid_files_are_refused(api):
    invalid = {
        "texto": b"nao sou midia",
        "svg": b"<svg xmlns='http://www.w3.org/2000/svg'/>",
        "html": b"<html><script>alert(1)</script></html>",
        "gif": picture("GIF"),
        "truncada": picture()[:400],
        "pixels": picture("PNG", (8000, 7000)),
        "video_truncado": MP4[: len(MP4) // 2],
        "video_so_assinatura": MP4[:32] + b"\x00" * 200,
        "audio_so_assinatura": b"ID3\x04" + b"\x00" * 200,
        "m4a_sem_som": b"\x00\x00\x00\x18ftypM4A " + MP4[12:],
        "heic": b"\x00\x00\x00\x18ftypheic" + b"\x00" * 50,
        "imagem_grande": picture() + b"\x00" * (50 * 1024 * 1024),
        "video_grande": MP4 + b"\x00" * (50 * 1024 * 1024),
    }
    codes = {name: upload(api, raw).status_code for name, raw in invalid.items()}
    assert set(codes.values()) == {422}, codes
    empty = api.post(URL, data=FORM, files={"file": ("vazio", b"")})
    assert empty.status_code == 422


def test_large_bodies_are_refused_before_reading(api, new_client):
    big = b"\x00" * (52 * 1024 * 1024)
    assert upload(api, big).status_code == 413
    files = {"file": ("x", b"\x00" * (2 * 1024 * 1024))}
    assert new_client().post(URL, data=FORM, files=files).status_code == 413


def test_update_metadata_and_products(api, make_product):
    first, second = make_product(), make_product(name="Cafeteira")
    media = upload(api, product_ids=[first["id"]]).json()
    path = f"{URL}/{media['id']}"

    renamed = api.put(path, json=metadata(media, title="Outro título", product_ids=[second["id"]]))
    assert renamed.status_code == 200, renamed.text
    assert renamed.json()["title"] == "Outro título"
    assert [p["id"] for p in renamed.json()["products"]] == [second["id"]]
    # Origem e licença exigem nova confirmação do direito de uso.
    change = metadata(renamed.json(), license="cc_by", attribution="Foto: Ana")
    assert api.put(path, json=change).status_code == 422
    assert api.put(path, json=change | {"rights_confirmed": True}).status_code == 200

    # A troca de produto aparece no histórico dos dois.
    for product in (first, second):
        params = {"product_id": product["id"], "entity_type": "media"}
        events = api.get("/api/v1/history", params=params).json()["items"]
        assert any("products" in event["changes"] for event in events)


def test_link_to_deleted_product_is_kept_for_restore(api, make_product):
    product = make_product()
    media = upload(api, product_ids=[product["id"]]).json()
    path = f"{URL}/{media['id']}"
    api.delete(f"/api/v1/products/{product['id']}")
    current = api.get(path).json()
    assert current["products"] == []
    api.put(path, json=metadata(current, title="Renomeada"))
    restored = api.post(f"/api/v1/products/{product['id']}/restore").json()
    assert [item["title"] for item in restored["media"]] == ["Renomeada"]


def test_filters(api, make_product):
    product = make_product()
    upload(api, title="Vitrine azul", product_ids=[product["id"]])
    upload(api, MP4, title="Demonstração", origin="seller", license="written_permission")

    def titles(**params):
        return [item["title"] for item in api.get(URL, params=params).json()["items"]]

    assert titles() == ["Demonstração", "Vitrine azul"]
    assert titles(q="demonstracao") == titles(kind="video") == ["Demonstração"]
    assert titles(origin="seller") == titles(license="written_permission") == ["Demonstração"]
    assert titles(product_id=product["id"]) == titles(license="own_rights") == ["Vitrine azul"]


def test_expired_license_is_flagged_and_leaves_the_score(api, make_product, db):
    from sqlalchemy import text

    product = make_product()
    media = upload(api, product_ids=[product["id"]], license_expires_on="2099-12-31").json()
    path = f"/api/v1/products/{product['id']}"
    with_image = float(api.get(path).json()["score"]["value"])
    db.execute(text("UPDATE media_assets SET license_expires_on = '2020-01-01'"))
    db.commit()
    after = api.get(path).json()
    assert after["media"][0]["license_expired"] is True
    assert float(after["score"]["value"]) == with_image - 5
    # Corrigir o título continua possível; a licença vencida segue sinalizada.
    current = api.get(f"{URL}/{media['id']}").json()
    assert api.put(f"{URL}/{media['id']}", json=metadata(current, title="Nova")).status_code == 200


PDF = b"%PDF-1.4\n% recibo de teste\n%%EOF\n"


def send_proof(client, media_id, raw=PDF):
    return client.post(f"{URL}/{media_id}/license-proofs", files={"file": ("recibo.pdf", raw)})


def test_license_proof_is_kept_and_expires_with_license_changes(api):
    media = upload(api, tone(), origin="stock_library", license="commercial_license").json()
    path = f"{URL}/{media['id']}"
    assert media["license_proven"] is False
    assert api.get(f"{path}/license-proof").status_code == 404

    proven = send_proof(api, media["id"])
    assert proven.status_code == 201, proven.text
    assert proven.json()["license_proven"] is True
    stored = api.get(f"{path}/license-proof")
    assert stored.content == PDF
    assert stored.headers["content-disposition"].startswith("attachment")

    # Outro título não muda a licença; outra fonte exige comprovante novo.
    renamed = api.put(path, json=metadata(proven.json(), title="Trilha calma")).json()
    assert renamed["license_proven"] is True
    change = metadata(renamed, source_url="https://exemplo.com.br/x", rights_confirmed=True)
    assert api.put(path, json=change).json()["license_proven"] is False
    assert send_proof(api, media["id"], picture("PNG")).json()["license_proven"] is True
    assert api.get(f"{path}/license-proof").headers["content-type"] == "image/png"


def test_own_work_is_proven_by_the_owner_statement(api):
    assert upload(api, tone()).json()["license_proven"] is True
    other = upload(api, tone(), origin="other", license="own_rights").json()
    assert other["license_proven"] is False


def test_invalid_proofs_are_refused(api, new_client):
    media = upload(api, tone(), license="public_domain").json()
    for raw in (b"texto", b"%PDF-" + b"0" * (5 * 1024 * 1024), MP4):
        assert send_proof(api, media["id"], raw).status_code == 422
    assert send_proof(api, media["id"], b"%PDF-" + b"0" * (7 * 1024 * 1024)).status_code == 413
    assert send_proof(new_client(), media["id"]).status_code == 401
    assert api.get(f"{URL}/{media['id']}").json()["proof_sent_at"] is None


def noisy(size, image_format):
    """Uma imagem que não comprime bem, como uma foto."""
    image = Image.effect_noise(size, 80).convert("RGB")
    buffer = BytesIO()
    image.save(buffer, image_format, **({"quality": 100} if image_format == "JPEG" else {}))
    return buffer.getvalue()


def test_phone_photo_is_reduced_instead_of_refused(api):
    raw = noisy((5712, 4284), "JPEG")
    assert len(raw) > 5 * 1024 * 1024
    media = upload(api, raw).json()
    assert (media["width"], media["height"]) == (4096, 3072)
    stored = api.get(f"{URL}/{media['id']}/file").content
    assert Image.open(BytesIO(stored)).size == (4096, 3072)
    assert media["size_bytes"] == len(stored) < len(raw)


def test_big_lossless_image_is_stored_smaller(api):
    media = upload(api, noisy((2000, 1500), "PNG")).json()
    assert media["content_type"] == "image/jpeg"
    assert (media["width"], media["height"]) == (2000, 1500)


def test_iphone_photo_is_converted(api):
    raw = (Path(__file__).parent / "files" / "foto.heic").read_bytes()
    media = upload(api, raw).json()
    assert (media["kind"], media["content_type"]) == ("image", "image/jpeg")
    assert (media["width"], media["height"]) == (640, 480)
    stored = Image.open(BytesIO(api.get(f"{URL}/{media['id']}/file").content)).convert("RGB")
    expected = {(80, 60): (242, 182, 50), (400, 300): (11, 99, 82)}
    for place, color in expected.items():
        pairs = zip(stored.getpixel(place), color, strict=True)
        assert max(abs(a - b) for a, b in pairs) <= 12
    assert upload(api, raw[:300]).status_code == 422


def test_browser_keeps_the_image_but_always_asks(api):
    media = upload(api).json()
    for size in ("thumb", "full"):
        path = f"{URL}/{media['id']}/file?size={size}"
        first = api.get(path)
        assert first.headers["cache-control"] == "private, no-cache"
        again = {"If-None-Match": first.headers["etag"]}
        second = api.get(path, headers=again)
        assert (second.status_code, second.content) == (304, b"")
        assert api.get(path, headers={"If-None-Match": '"outra"'}).status_code == 200
    api.delete(f"{URL}/{media['id']}")
    assert api.get(path, headers=again).status_code == 404
    api.post("/api/v1/auth/logout")
    assert api.get(path, headers=again).status_code == 401
