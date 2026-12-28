"""Limpeza automática: apaga só o que foi publicado, dias depois, e nunca na dúvida."""

import uuid

import pytest

from app.modules.video import retention
from app.modules.video.jobs import job_path, original_path
from tests.samples import photo
from tests.test_connections import connect, networks  # noqa: F401  (fixture)
from tests.test_posts import (  # noqa: F401  (fixtures)
    approve,
    edited,
    make_export,
    new_posts,
    ready,
)
from tests.test_publishing import ask, net, sql, switch, work  # noqa: F401  (fixture)
from tests.test_video import add_media

URL = "/api/v1/video-retention"
MANUAL = "/api/v1/publications/manual"


def turn(api, enabled=True, confirmed=True):
    return api.put(URL, json={"enabled": enabled, "confirmed": confirmed})


def later(days):
    """O tempo passa: publicações e a escolha de ligar ficam mais antigas."""
    sql(
        "UPDATE publications SET finished_at = finished_at - make_interval(days => :days)",
        days=days,
    )
    sql(
        "UPDATE retention_settings SET enabled_at = enabled_at - make_interval(days => :days)",
        days=days,
    )


def by_hand(api, post):
    payload = {
        "request_key": str(uuid.uuid4()),
        "post_id": post["id"],
        "base_revision": post["revision"],
    }
    response = api.post(MANUAL, json=payload)
    assert response.status_code == 201, response.text
    return response.json()


def item(api):
    [found] = api.get(URL).json()["items"]
    return found


@pytest.fixture
def approved(api, ready):  # noqa: F811
    def _make(networks=("instagram",)):  # noqa: F811
        posts, job, _, product = ready(networks)
        return [approve(api, post) for post in posts], job, product

    return _make


def kept(db, job):
    """A limpeza rodou e o arquivo continua."""
    assert retention.clean(db) == 0
    return job_path(uuid.UUID(job["id"])).is_file()


def test_starts_off_and_needs_confirmation(api, db, approved):
    [post], job, _ = approved()
    by_hand(api, post)
    later(400)
    assert api.get(URL).json()["enabled"] is False
    assert item(api)["delete_on"] is None
    assert kept(db, job)
    assert turn(api, confirmed=False).status_code == 422
    assert turn(api).json()["enabled"] is True
    # Ligar não apaga na hora o que é antigo: sobra um dia para marcar Manter.
    assert item(api)["delete_on"] is not None
    assert kept(db, job)
    later(1)
    assert retention.clean(db) == 1


def test_deletes_only_the_video_and_only_after_seven_days(api, db, approved):
    [post], job, product = approved()
    turn(api)
    by_hand(api, post)
    path = job_path(uuid.UUID(job["id"]))
    sent, preview = original_path(uuid.UUID(job["id"])), uuid.uuid4()
    sent.write_bytes(b"enviado")
    job_path(preview).write_bytes(b"previa")
    sql(
        "INSERT INTO video_jobs (id, video_id, kind, status, progress, revision, spec, media)"
        " SELECT :id, video_id, 'preview', 'succeeded', 100, revision, spec, media"
        " FROM video_jobs WHERE id = :job",
        id=preview,
        job=job["id"],
    )
    # Outro vídeo do mesmo produto, sem publicação, não entra na conta.
    other = job_path(uuid.uuid4())
    other.write_bytes(b"outro")
    later(6)
    assert kept(db, job)
    publication = api.get("/api/v1/publications").json()["items"]
    draft = api.get(f"/api/v1/post-drafts/{post['id']}").json()
    later(1)
    assert retention.clean(db) == 1
    assert [path.exists(), sent.exists(), job_path(preview).exists(), other.exists()] == [
        False,
        False,
        False,
        True,
    ]
    # Textos, publicação e produto ficam iguais.
    after = api.get(f"/api/v1/post-drafts/{post['id']}").json()
    for field in ("caption", "hashtags", "status", "link", "text"):
        assert after[field] == draft[field]
    [now] = api.get("/api/v1/publications").json()["items"]
    assert (now["id"], now["text"]) == (publication[0]["id"], publication[0]["text"])
    assert api.get(f"/api/v1/products/{product['id']}").status_code == 200
    panel = api.get(URL).json()
    assert panel["items"] == []
    assert [found["id"] for found in panel["removed"]] == [job["id"]]
    [event] = [
        found for found in api.get("/api/v1/history").json()["items"] if "file" in found["changes"]
    ]
    assert "7 dias após a publicação" in event["changes"]["file"]["to"]
    assert retention.clean(db) == 0


def test_waits_for_every_chosen_network(api, db, approved):
    [first, second], job, _ = approved(("instagram", "tiktok"))
    turn(api)
    by_hand(api, first)
    later(30)
    assert item(api)["reason"] == "TikTok: ainda não foi publicado"
    assert kept(db, job)
    by_hand(api, second)
    assert kept(db, job)
    later(7)
    assert retention.clean(db) == 1


@pytest.mark.parametrize(
    ("status", "reason"),
    [
        ("waiting", "agendada"),
        ("sending", "andamento"),
        ("processing", "processando"),
        ("publishing", "andamento"),
        ("uncertain", "incerto"),
        ("inbox", "TikTok"),
        ("failed", "falhou"),
        ("missed", "falhou"),
        ("canceled", "ainda não foi publicado"),
    ],
)
def test_nothing_is_deleted_without_confirmation(
    api,
    db,
    net,  # noqa: F811
    approved,
    status,
    reason,  # noqa: F811
):
    [post], job, _ = approved()
    [account] = connect(api, net, "instagram")["connections"]
    switch(api)
    assert ask(api, account, post).status_code == 201
    turn(api)
    sql(
        "UPDATE publications SET status = :status, message = 'motivo', finished_at = now()",
        status=status,
    )
    later(60)
    assert reason in item(api)["reason"]
    assert kept(db, job)


def test_failure_then_success_counts_from_the_success(api, db, net, approved):  # noqa: F811
    [post], job, _ = approved()
    [account] = connect(api, net, "instagram")["connections"]
    switch(api)
    turn(api)
    net.fail_on = {"/rupload": (400, b"x")}
    ask(api, account, post)
    work()
    later(30)
    assert "falhou" in item(api)["reason"]
    net.fail_on = {}
    ask(api, account, post)
    work()
    assert item(api)["reason"] is None
    assert kept(db, job)
    later(7)
    assert retention.clean(db) == 1


def test_lost_answer_keeps_the_file(api, db, net, approved):  # noqa: F811
    """A rede pode ter publicado, mas sem certeza o arquivo fica e nada é reenviado."""
    [post], job, _ = approved()
    [account] = connect(api, net, "instagram")["connections"]
    switch(api)
    turn(api)
    net.fail_on["/media_publish"] = (500, b"")
    ask(api, account, post)
    work(12)
    later(60)
    assert net.published == []
    assert "incerto" in item(api)["reason"]
    assert kept(db, job)


def test_keep_and_turning_off_win(api, db, approved):
    [post], job, _ = approved()
    turn(api)
    by_hand(api, post)
    later(30)
    keep = f"/api/v1/video-jobs/{job['id']}/keep"
    assert api.put(keep, json={"keep": True}).json()["items"][0]["keep"] is True
    assert kept(db, job)
    api.put(keep, json={"keep": False})
    turn(api, enabled=False)
    assert kept(db, job)
    turn(api)
    later(2)
    assert retention.clean(db) == 1
    assert api.put(keep, json={"keep": True}).status_code == 409


def test_library_media_is_never_touched(api, db, approved, make_product):
    [post], _, product = approved()
    media = add_media(api, photo(), product_ids=[product["id"]])
    turn(api)
    by_hand(api, post)
    later(30)
    assert retention.clean(db) == 1
    assert api.get(f"/api/v1/media/{media['id']}/file").status_code == 200


def test_new_draft_of_the_same_video_holds_the_file(api, db, approved):
    [post], job, product = approved()
    turn(api)
    by_hand(api, post)
    later(30)
    new_posts(api, product, ("tiktok",), video_job_id=job["id"])
    assert kept(db, job)


def test_requires_login(new_client):
    stranger = new_client()
    assert stranger.get(URL).status_code == 401
    assert turn(stranger).status_code == 401
