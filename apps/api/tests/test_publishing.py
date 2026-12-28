"""Publicação por API: confirmação, envio, dúvida, agenda e proteção contra repetição.

A rede é simulada (tests/fake_networks.py). Isto não prova a publicação real.
"""

import re
import signal
import subprocess
import sys
import threading
import time
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from pydantic import SecretStr
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from app.core.config import get_settings
from app.core.database import get_engine, get_sessionmaker
from app.modules.connections import client as platform_client
from app.modules.publishing import base, engine, instagram, tiktok
from app.modules.publishing.engine import run_once
from tests.conftest import run_alembic
from tests.test_connections import connect, networks  # noqa: F401  (fixture)
from tests.test_posts import (  # noqa: F401  (fixtures)
    VIDEO_BYTES,
    approve,
    edited,
    make_export,
    new_posts,
    ready,
    review,
)

URL = "/api/v1/publications"
ACTIVE = ("waiting", "sending", "processing", "publishing", "uncertain", "inbox")


@pytest.fixture
def net(networks, monkeypatch, tmp_path):  # noqa: F811
    monkeypatch.setattr(instagram, "RUPLOAD", f"{networks.url}/rupload")
    monkeypatch.setattr(tiktok, "UPLOAD_URL", re.compile(re.escape(networks.url)))
    monkeypatch.setattr(base, "ALIVE_FILE", tmp_path / "vivo")
    return networks


def sql(statement, **values):
    with get_engine().begin() as connection:
        connection.execute(text(statement), values)


def work(rounds=6):
    """O publicador, sem esperar os intervalos entre as consultas."""
    for _ in range(rounds):
        with get_sessionmaker()() as db:
            run_once(db)
        sql("UPDATE publications SET next_check_at = now() WHERE next_check_at IS NOT NULL")


def switch(api, network="instagram", publishing=True, scheduling=False):
    payload = {"publishing_enabled": publishing, "scheduling_enabled": scheduling}
    return api.put(f"{URL}/settings/{network}", json=payload)


@pytest.fixture
def prepared(api, net, ready):  # noqa: F811
    """Conta conectada, publicação ligada e um rascunho aprovado."""

    def _make(network="instagram"):
        [account] = connect(api, net, network)["connections"]
        assert switch(api, network).status_code == 200
        [post], *_ = ready((network,))
        return account, approve(api, post)

    return _make


def ask(api, account, post, **changes):
    payload = {
        "request_key": str(uuid.uuid4()),
        "post_id": post["id"],
        "base_revision": post["revision"],
        "connection_id": account["id"],
        "mode": "direct" if post["network"] == "instagram" else "draft",
        "confirmed": True,
    }
    return api.post(URL, json=payload | changes)


def asked(api, account, post, **changes):
    response = ask(api, account, post, **changes)
    assert response.status_code == 201, response.text
    return response.json()


def seen(api, publication):
    return api.get(f"{URL}/{publication['id']}").json()


def validated(api, account):
    sql("UPDATE social_connections SET validated_at = now() WHERE id = :id", id=account["id"])
    assert switch(api, scheduling=True).status_code == 200


def in_minutes(minutes):
    return (datetime.now(UTC) + timedelta(minutes=minutes)).isoformat()


# --- desligado por padrão ---


def test_everything_starts_off(api, net, ready):  # noqa: F811
    central = api.get(f"{URL}/central").json()
    assert central["publisher_alive"] is False
    for network in central["networks"]:
        assert not network["publishing_enabled"] and not network["scheduling_enabled"]
        assert network["accounts"] == []
        assert switch(api, network["network"]).status_code == 409
    [account] = connect(api, net, "instagram")["connections"]
    [post], *_ = ready()
    post = approve(api, post)
    response = ask(api, account, post)
    assert response.status_code == 409 and "desligada" in response.json()["detail"]
    work()
    assert net.drafts == net.published == []


def test_needs_explicit_confirmation(api, net, prepared):
    account, post = prepared()
    assert ask(api, account, post, confirmed=False).status_code == 422
    assert ask(api, account, post, confirmed=None).status_code == 422
    assert ask(api, account, post, base_revision=99).status_code == 409


def test_routes_require_login_and_origin(api, net, prepared, new_client):
    account, post = prepared()
    publication = asked(api, account, post)
    stranger = new_client()
    evil = {"Origin": "http://evil.example"}
    for path in ("central", "ready", publication["id"], f"creator/{account['id']}"):
        assert stranger.get(f"{URL}/{path}").status_code == 401
    assert ask(stranger, account, post).status_code == 401
    for action in ("cancel", "check", "validate"):
        assert stranger.post(f"{URL}/{publication['id']}/{action}").status_code == 401
        response = api.post(f"{URL}/{publication['id']}/{action}", headers=evil)
        assert response.status_code == 403


# --- Instagram ---


def test_instagram_publishes_what_was_approved(api, net, prepared):
    account, post = prepared()
    publication = asked(api, account, post)
    assert publication["status"] == "waiting"
    work()
    done = seen(api, publication)
    assert (done["status"], done["source"]) == ("published", "platform")
    assert done["media_id"] == "media1"
    assert done["permalink"] == "https://www.instagram.com/reel/abc/"
    assert net.published == ["item1"]
    assert net.received["item1"] == VIDEO_BYTES
    [item] = net.drafts
    assert item["caption"] == post["text"]
    assert (item["media_type"], item["share_to_feed"]) == ("REELS", "true")
    steps = [event["status"] for event in done["events"]]
    assert steps == ["waiting", "sending", "processing", "publishing", "published"]
    # Trabalhar mais não repete.
    work()
    assert len(net.published) == 1
    history = api.get("/api/v1/history?entity_type=publication").json()["items"]
    assert [event["action"] for event in history] == ["updated", "created"]


def test_waits_while_the_network_processes(api, net, prepared):
    account, post = prepared()
    net.container_status = "IN_PROGRESS"
    publication = asked(api, account, post)
    work()
    assert seen(api, publication)["status"] == "processing"
    assert net.published == []
    net.container_status = "FINISHED"
    work()
    assert seen(api, publication)["status"] == "published"


def test_gives_up_processing_without_publishing(api, net, prepared):
    account, post = prepared()
    net.container_status = "IN_PROGRESS"
    publication = asked(api, account, post)
    work()
    sql("UPDATE publications SET sent_at = now() - interval '31 minutes'")
    work()
    done = seen(api, publication)
    assert done["status"] == "failed" and "Nada foi publicado" in done["message"]
    assert net.published == []


@pytest.mark.parametrize(
    ("setup", "message"),
    [
        (lambda net: setattr(net, "quota", (100, 100)), "100 publicações"),
        (lambda net: setattr(net, "container_status", "ERROR"), "2207026"),
        (lambda net: net.fail_on.update({"/media": (400, b'{"error":{"code":9}}')}), "código 9"),
        (lambda net: net.fail_on.update({"/rupload": (400, b"x")}), "recusou o arquivo"),
        (lambda net: net.fail_on.update({"/rupload": (500, b"x")}), "problemas"),
        (lambda net: net.fail_on.update({"/graph/item": (400, b"{}")}), "não terminou"),
    ],
)
def test_failures_before_publishing_free_the_draft(api, net, prepared, setup, message):
    account, post = prepared()
    setup(net)
    publication = asked(api, account, post)
    work()
    sql("UPDATE publications SET sent_at = now() - interval '31 minutes'")
    work()
    done = seen(api, publication)
    assert done["status"] == "failed" and message in done["message"]
    assert "Nada foi publicado" in done["message"]
    assert net.published == []
    net.fail_on, net.quota, net.container_status = {}, (0, 100), "FINISHED"
    again = asked(api, account, post)
    work()
    assert seen(api, again)["status"] == "published"


# --- resposta perdida ---


def test_lost_answer_is_never_sent_again(api, net, prepared):
    """A rede publicou, mas a resposta não chegou."""
    account, post = prepared()
    net.fail_on["/media_publish"] = (500, b"")
    net.fail_after.add("/media_publish")
    publication = asked(api, account, post)
    work(2)
    assert seen(api, publication)["status"] == "uncertain"
    assert ask(api, account, post).status_code == 409
    work()
    done = seen(api, publication)
    assert (done["status"], done["source"], done["media_id"]) == ("published", "platform", None)
    assert len(net.published) == 1


def test_doubt_waits_for_the_person(api, net, prepared):
    """A rede não publicou nem respondeu: o sistema consulta, mas não reenvia."""
    account, post = prepared()
    net.fail_on["/media_publish"] = (500, b"")
    publication = asked(api, account, post)
    work(12)
    doubt = seen(api, publication)
    assert doubt["status"] == "uncertain" and doubt["can_resolve"]
    assert net.published == [] and net.paths().count("POST /graph/17841/media_publish") == 1
    assert api.post(f"{URL}/{publication['id']}/cancel").status_code == 409
    path = f"{URL}/{publication['id']}/resolve"
    assert (
        api.post(path, json={"published": True, "url": "https://evil.example/x"}).status_code == 422
    )
    assert api.post(path, json={"published": False}).json()["status"] == "failed"
    assert api.post(path, json={"published": False}).status_code == 409


def test_doubt_ends_when_the_network_discards_the_item(api, net, prepared):
    account, post = prepared()
    net.fail_on["/media_publish"] = (500, b"")
    publication = asked(api, account, post)
    work(3)
    net.container_status = "EXPIRED"
    work(1)
    assert seen(api, publication)["status"] == "failed"


@pytest.mark.parametrize(("published", "status"), [(True, "published"), (False, "failed")])
def test_refusal_is_checked_before_believing(api, net, prepared, published, status):
    account, post = prepared()
    net.fail_on["/media_publish"] = (400, b'{"error":{"code":9007}}')
    if published:
        net.fail_after.add("/media_publish")
    publication = asked(api, account, post)
    work()
    assert seen(api, publication)["status"] == status


@pytest.mark.parametrize(("status", "result"), [("sending", "failed"), ("publishing", "uncertain")])
def test_crash_in_the_middle(api, net, prepared, status, result):
    account, post = prepared()
    publication = asked(api, account, post)
    sql(
        "UPDATE publications SET status = :status, remote_id = 'item9', sent_at = now(),"
        " heartbeat_at = now() - interval '1 minute'",
        status=status,
    )
    work(1)
    assert seen(api, publication)["status"] == status
    sql("UPDATE publications SET heartbeat_at = now() - interval '6 minutes'")
    work(1)
    assert seen(api, publication)["status"] == result
    assert net.published == []


# --- repetição ---


def test_same_request_twice_is_one_publication(api, net, prepared):
    account, post = prepared()
    key = str(uuid.uuid4())
    first = asked(api, account, post, request_key=key)
    assert asked(api, account, post, request_key=key)["id"] == first["id"]
    assert ask(api, account, post).status_code == 409
    work()
    assert asked(api, account, post, request_key=key)["id"] == first["id"]
    assert len(net.published) == 1


def test_simultaneous_requests_create_only_one(api, net, prepared):
    account, post = prepared()
    codes = []
    threads = [
        threading.Thread(target=lambda: codes.append(ask(api, account, post).status_code))
        for _ in range(4)
    ]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert sorted(codes) == [201, 409, 409, 409]


def test_same_video_in_another_draft_is_refused(api, net, prepared):
    account, post = prepared()
    asked(api, account, post)
    [copy] = new_posts(
        api,
        post["product"],
        video_job_id=post["video_job"]["id"],
        link_id=post["link"]["id"],
        content_id=post["content_id"],
        allow_repeated=True,
    )
    response = ask(api, account, approve(api, edited(api, copy, caption=post["caption"] + " #ad")))
    assert response.status_code == 409 and "vídeo já tem" in response.json()["detail"]


def test_database_itself_refuses_a_repeat(api, net, prepared):
    account, post = prepared()
    asked(api, account, post)
    columns = (
        "post_id, connection_id, video_job_id, network, mode, status, scheduled, due_at,"
        " post_revision, text, link_url, options"
    )
    with pytest.raises(IntegrityError):
        sql(
            f"INSERT INTO publications (id, request_key, {columns})"  # noqa: S608
            f" SELECT gen_random_uuid(), gen_random_uuid(), {columns} FROM publications"
        )


def test_two_publishers_do_not_send_the_same_request(api, net, prepared):
    account, post = prepared()
    asked(api, account, post)
    net.delay = 0.05
    threads = [threading.Thread(target=work) for _ in range(3)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert net.published == ["item1"] and len(net.drafts) == 1


# --- mudanças depois da confirmação ---


@pytest.mark.parametrize("change", ["reopen", "link", "account", "file", "missing", "delete"])
def test_changes_after_confirming_stop_the_sending(api, net, prepared, video_dir, change):
    account, post = prepared()
    publication = asked(api, account, post)
    file = video_dir / f"{post['video_job']['id']}.mp4"
    match change:
        case "reopen":
            review(api, post, "reopen")
        case "link":
            sql("UPDATE affiliate_links SET url = 'https://s.shopee.com.br/outro'")
        case "account":
            api.delete(f"/api/v1/connections/{account['id']}")
        case "file":
            file.write_bytes(b"outro video")
        case "missing":
            file.unlink()
        case "delete":
            api.delete(f"/api/v1/post-drafts/{post['id']}")
    work()
    done = seen(api, publication)
    assert done["status"] == "failed" and "Nada foi publicado" in done["message"]
    assert net.drafts == []


def test_changes_while_processing_stop_the_publishing(api, net, prepared):
    account, post = prepared()
    net.container_status = "IN_PROGRESS"
    publication = asked(api, account, post)
    work(2)
    review(api, post, "reopen")
    net.container_status = "FINISHED"
    work()
    assert seen(api, publication)["status"] == "failed"
    assert net.published == []


def test_cancel_before_and_during_the_upload(api, net, prepared, monkeypatch):
    account, post = prepared()
    publication = asked(api, account, post)
    assert api.post(f"{URL}/{publication['id']}/cancel").json()["status"] == "canceled"
    work()
    assert net.drafts == []

    publication = asked(api, account, post)
    net.on_upload = lambda: api.post(f"{URL}/{publication['id']}/cancel")
    work()
    assert seen(api, publication)["status"] == "canceled"
    assert net.published == []


def test_turning_off_stops_what_is_waiting(api, net, prepared):
    account, post = prepared()
    publication = asked(api, account, post)
    assert switch(api, publishing=False).status_code == 200
    assert seen(api, publication)["status"] == "canceled"
    work()
    assert net.drafts == []


# --- agenda ---


def test_schedule_only_after_seeing_a_real_publication(api, net, prepared):
    account, post = prepared()
    assert switch(api, scheduling=True).status_code == 409
    response = ask(api, account, post, scheduled_for=in_minutes(30))
    assert response.status_code == 409 and "agendamento" in response.json()["detail"]

    publication = asked(api, account, post)
    path = f"{URL}/{publication['id']}/validate"
    assert api.post(path).status_code == 409
    work()
    assert seen(api, publication)["can_validate"]
    assert not api.post(path).json()["can_validate"]
    assert api.get("/api/v1/connections").json()[0]["validated"] is True
    assert switch(api, scheduling=True).status_code == 200


def test_manual_record_does_not_validate_the_account(api, net, prepared):
    _, post = prepared()
    payload = {
        "request_key": str(uuid.uuid4()),
        "post_id": post["id"],
        "base_revision": post["revision"],
        "url": "https://www.instagram.com/reel/xyz/",
    }
    done = api.post(f"{URL}/manual", json=payload)
    assert done.status_code == 201, done.text
    assert (done.json()["status"], done.json()["source"]) == ("published", "admin")
    assert api.post(f"{URL}/{done.json()['id']}/validate").status_code == 409


def test_schedule_waits_for_the_time(api, net, prepared):
    account, post = prepared()
    validated(api, account)
    for wrong in (in_minutes(1), in_minutes(-10), in_minutes(60 * 24 * 31)):
        assert ask(api, account, post, scheduled_for=wrong).status_code == 422
    assert ask(api, account, post, scheduled_for="2030-01-01T10:00:00").status_code == 422
    publication = asked(api, account, post, scheduled_for=in_minutes(30))
    work()
    assert seen(api, publication)["status"] == "waiting" and net.drafts == []
    sql("UPDATE publications SET due_at = now()")
    work()
    assert seen(api, publication)["status"] == "published"


def test_late_schedule_is_missed_not_published(api, net, prepared):
    account, post = prepared()
    validated(api, account)
    publication = asked(api, account, post, scheduled_for=in_minutes(30))
    sql("UPDATE publications SET due_at = now() - interval '16 minutes'")
    work()
    done = seen(api, publication)
    assert done["status"] == "missed" and "não estava ligado" in done["message"]
    assert net.drafts == []
    asked(api, account, post)


def test_schedule_beyond_the_access_is_refused(api, net, prepared):
    account, post = prepared()
    validated(api, account)
    sql("UPDATE social_connections SET expires_at = now() + interval '1 hour'")
    assert ask(api, account, post, scheduled_for=in_minutes(120)).status_code == 422


def test_turning_schedule_off_keeps_immediate_requests(api, net, prepared):
    account, post = prepared()
    validated(api, account)
    publication = asked(api, account, post, scheduled_for=in_minutes(30))
    assert switch(api).status_code == 200
    assert seen(api, publication)["status"] == "canceled"
    now = asked(api, account, post)
    assert switch(api).status_code == 200
    assert seen(api, now)["status"] == "waiting"


# --- TikTok ---


def test_tiktok_goes_to_the_inbox(api, net, prepared):
    account, post = prepared("tiktok")
    assert api.get(f"{URL}/central").json()["networks"][0]["accounts"][0]["modes"] == ["draft"]
    assert ask(api, account, post, mode="direct").status_code == 409
    assert switch(api, "tiktok", scheduling=True).status_code == 409
    assert ask(api, account, post, scheduled_for=in_minutes(30)).status_code == 409
    publication = asked(api, account, post)
    work()
    waiting = seen(api, publication)
    assert waiting["status"] == "inbox" and waiting["can_resolve"]
    assert net.received["envio1"] == VIDEO_BYTES
    assert net.ranges == [f"bytes 0-{len(VIDEO_BYTES) - 1}/{len(VIDEO_BYTES)}"]
    assert "inbox" in net.drafts[0]["caminho"] and "post_info" not in net.drafts[0]
    net.tiktok_status = {"status": "PUBLISH_COMPLETE", "publicaly_available_post_id": [987]}
    work()
    done = seen(api, publication)
    assert (done["status"], done["media_id"], done["source"]) == ("published", "987", "platform")


def test_tiktok_lost_upload_answer(api, net, prepared):
    account, post = prepared("tiktok")
    net.fail_on["/envio/"] = (500, b"")
    net.fail_after.add("/envio/")
    publication = asked(api, account, post)
    work(1)
    assert seen(api, publication)["status"] == "uncertain"
    work()
    assert seen(api, publication)["status"] == "inbox"
    assert len(net.drafts) == 1


def test_tiktok_failure_and_unknown_upload_address(api, net, prepared, monkeypatch):
    account, post = prepared("tiktok")
    net.tiktok_status = {"status": "FAILED", "fail_reason": "duration_check"}
    publication = asked(api, account, post)
    work()
    assert "duration_check" in seen(api, publication)["message"]
    monkeypatch.setattr(tiktok, "UPLOAD_URL", re.compile(r"https://x\.tiktokapis\.com/"))
    net.received.clear()
    publication = asked(api, account, post)
    work()
    assert seen(api, publication)["status"] == "failed" and net.received == {}


@pytest.mark.parametrize(
    ("url", "valid"),
    [
        ("https://open-upload.tiktokapis.com/video/?a=1", True),
        ("https://upload.us.tiktokapis.com/v", True),
        ("http://open-upload.tiktokapis.com/", False),
        ("https://tiktokapis.com.evil.example/", False),
        ("https://evil.example/a.tiktokapis.com/", False),
        ("https://a@evil.example/.tiktokapis.com/", False),
    ],
)
def test_tiktok_upload_address_stays_in_its_domain(url, valid):
    assert bool(tiktok.UPLOAD_URL.match(url)) is valid


def test_tiktok_splits_big_files(api, net, prepared, monkeypatch):
    monkeypatch.setattr(tiktok, "MAX_SINGLE_CHUNK", 10_000)
    monkeypatch.setattr(tiktok, "CHUNK", 7_000)
    account, post = prepared("tiktok")
    asked(api, account, post)
    work()
    total = len(VIDEO_BYTES)
    assert net.received["envio1"] == VIDEO_BYTES
    assert net.ranges == [
        f"bytes 0-6999/{total}",
        f"bytes 7000-13999/{total}",
        f"bytes 14000-{total - 1}/{total}",
    ]
    assert net.drafts[0]["source_info"]["total_chunk_count"] == 3


def test_tiktok_renews_the_access_before_sending(api, net, prepared):
    net.expires_in = 60
    account, post = prepared("tiktok")
    net.expires_in = 86400
    publication = asked(api, account, post)
    work()
    assert seen(api, publication)["status"] == "inbox" and net.generation == 2


DIRECT = {"privacy_level": "PUBLIC_TO_EVERYONE", "allow_comment": True}


def test_tiktok_direct_only_with_permission_and_valid_choices(api, net, prepared, monkeypatch):
    monkeypatch.setattr(get_settings(), "tiktok_direct_post", True)
    net.tiktok_scopes += ",video.publish"
    account, post = prepared("tiktok")
    offered = api.get(f"{URL}/creator/{account['id']}").json()
    assert offered["name"] == "Loja Teste" and offered["duet_allowed"] is False
    assert offered["privacy_levels"]["SELF_ONLY"] == "Só eu"
    for options in (
        {},
        {"privacy_level": "FOLLOWER_OF_CREATOR"},
        DIRECT | {"allow_duet": True},
        {"privacy_level": "SELF_ONLY", "branded": True},
    ):
        assert ask(api, account, post, mode="direct", options=options).status_code == 409
    net.tiktok_status = {"status": "PUBLISH_COMPLETE"}
    publication = asked(api, account, post, mode="direct", options=DIRECT | {"branded": True})
    work()
    assert seen(api, publication)["status"] == "published"
    info = net.drafts[0]["post_info"]
    assert info["title"] == post["text"]
    assert (info["disable_comment"], info["disable_duet"], info["disable_stitch"]) == (
        False,
        True,
        True,
    )
    assert info["brand_content_toggle"] is True and info["brand_organic_toggle"] is False


# --- registro manual, listas e números ---


def test_manual_record_and_api_exclude_each_other(api, net, prepared):
    account, post = prepared()
    payload = {
        "request_key": str(uuid.uuid4()),
        "post_id": post["id"],
        "base_revision": post["revision"],
    }
    assert [item["id"] for item in api.get(f"{URL}/ready").json()] == [post["id"]]
    asked(api, account, post)
    assert api.get(f"{URL}/ready").json() == []
    assert api.post(f"{URL}/manual", json=payload).status_code == 409
    publication = api.get(URL).json()["items"][0]
    api.post(f"{URL}/{publication['id']}/cancel")
    assert api.post(f"{URL}/manual", json=payload | {"url": "http://x"}).status_code == 422
    assert api.post(f"{URL}/manual", json=payload).status_code == 201
    assert ask(api, account, post).status_code == 409
    assert api.get(URL, params={"status": "published"}).json()["total"] == 1
    assert api.get(URL, params={"status": "failed"}).json()["total"] == 0


def test_overview_separates_origins(api, net, prepared):
    empty = api.get("/api/v1/overview").json()
    assert empty["informed"]["clicks"] is None and empty["informed"]["commission"] is None
    account, post = prepared()
    before = api.get("/api/v1/overview").json()
    assert before["system"]["videos_waiting"] == 1 and before["system"]["videos"] == 1
    assert before["informed"]["links_valid"] == 1 and before["system"]["links_pending"] == 0
    asked(api, account, post)
    work()
    after = api.get("/api/v1/overview").json()
    assert after["platform"]["published"] == 1 and after["informed"]["published"] == 0
    assert after["system"]["videos_waiting"] == 0


def test_no_secrets_in_answers_or_logs(api, net, prepared, caplog):
    caplog.set_level("DEBUG")
    account, post = prepared()
    net.fail_on["/rupload"] = (400, b"pagina-loja_teste")
    publication = asked(api, account, post)
    work()
    shown = str(seen(api, publication)) + "\n".join(
        r.getMessage() for r in caplog.records if r.name.startswith("app")
    )
    for secret in ("pagina-", "segredo-", "ab" * 32):
        assert secret not in shown


def test_publisher_shows_it_is_alive(api, net):
    base.mark_alive()
    assert api.get(f"{URL}/central").json()["publisher_alive"] is True
    assert base.ALIVE_FILE.exists()
    base.mark_stopped()
    assert api.get(f"{URL}/central").json()["publisher_alive"] is False


def test_unreadable_key_fails_safely(api, net, prepared, monkeypatch):
    account, post = prepared()
    publication = asked(api, account, post)
    monkeypatch.setattr(get_settings(), "connections_key", SecretStr("cd" * 32))
    work()
    assert "CONNECTIONS_KEY" in seen(api, publication)["message"]


def test_slow_network_before_publishing(api, net, prepared, monkeypatch):
    account, post = prepared()
    publication = asked(api, account, post)
    monkeypatch.setattr(platform_client, "TIMEOUT_SECONDS", 0.1)
    net.delay = 0.4
    work(1)
    assert seen(api, publication)["status"] == "failed"


# --- situações ruins no meio do caminho ---

REVOKED = (400, b'{"error":{"code":190}}')


def test_access_revoked_while_processing(api, net, prepared):
    account, post = prepared()
    net.container_status = "IN_PROGRESS"
    publication = asked(api, account, post)
    work(2)
    net.fail_on["/graph/item"] = REVOKED
    work()
    done = seen(api, publication)
    assert done["status"] == "failed" and "Nada foi publicado" in done["message"]
    assert net.published == []


def test_access_revoked_during_a_doubt_leaves_it_to_the_person(api, net, prepared):
    account, post = prepared()
    net.fail_on["/media_publish"] = (500, b"")
    publication = asked(api, account, post)
    work(2)
    net.fail_on["/graph/item"] = REVOKED
    work()
    doubt = seen(api, publication)
    assert doubt["status"] == "uncertain" and "registre o que viu" in doubt["message"]
    link = "https://www.instagram.com/reel/visto/"
    path = f"{URL}/{publication['id']}/resolve"
    done = api.post(path, json={"published": True, "url": link}).json()
    assert (done["status"], done["source"], done["permalink"]) == ("published", "admin", link)
    # Foi a pessoa que informou: isso não valida a conta.
    assert not done["can_validate"]


@pytest.mark.parametrize("lookup", [(500, b""), (200, b'{"status_code":"IN_PROGRESS"}')])
def test_refusal_that_cannot_be_confirmed_is_a_doubt(api, net, prepared, lookup):
    account, post = prepared()
    publication = asked(api, account, post)
    work(1)
    # Só a consulta feita depois da recusa responde assim.
    original = instagram.InstagramPublisher.release

    def refused(self, *args):
        net.fail_on |= {"/media_publish": (400, b'{"error":{"code":9}}'), "/graph/item": lookup}
        return original(self, *args)

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(instagram.InstagramPublisher, "release", refused)
        work(1)
    assert seen(api, publication)["status"] == "uncertain"
    assert net.paths().count("POST /graph/17841/media_publish") == 1


def test_missing_address_does_not_undo_the_publication(api, net, prepared):
    account, post = prepared()
    net.fail_on["/graph/media1"] = (500, b"")
    publication = asked(api, account, post)
    work()
    done = seen(api, publication)
    assert (done["status"], done["media_id"], done["permalink"]) == ("published", "media1", None)


def test_cancel_stops_the_upload_itself(api, net, prepared, monkeypatch):
    monkeypatch.setattr(engine, "BEAT_SECONDS", 0)
    account, post = prepared()
    publication = asked(api, account, post)
    original = instagram.InstagramPublisher.upload

    def canceled_first(self, *args):
        assert api.post(f"{URL}/{publication['id']}/cancel").status_code == 200
        return original(self, *args)

    monkeypatch.setattr(instagram.InstagramPublisher, "upload", canceled_first)
    work()
    assert seen(api, publication)["status"] == "canceled"
    assert net.received == {} and net.published == []


@pytest.mark.parametrize("answer", [(500, b""), (403, b"")])
def test_tiktok_interrupted_between_parts(api, net, prepared, monkeypatch, answer):
    """Arquivo incompleto não vira rascunho: dá para dizer que falhou."""
    monkeypatch.setattr(tiktok, "MAX_SINGLE_CHUNK", 10_000)
    monkeypatch.setattr(tiktok, "CHUNK", 7_000)
    account, post = prepared("tiktok")
    net.fail_on["/envio/"] = answer
    publication = asked(api, account, post)
    work()
    assert seen(api, publication)["status"] == "failed"


def test_tiktok_that_never_finishes_becomes_a_doubt(api, net, prepared):
    account, post = prepared("tiktok")
    net.tiktok_status = {"status": "PROCESSING_UPLOAD"}
    publication = asked(api, account, post)
    work()
    assert seen(api, publication)["status"] == "processing"
    assert api.post(f"{URL}/{publication['id']}/cancel").status_code == 409
    sql("UPDATE publications SET sent_at = now() - interval '3 hours'")
    work(1)
    assert seen(api, publication)["status"] == "uncertain"
    net.tiktok_status = {"status": "NOVIDADE"}
    work(1)
    assert seen(api, publication)["status"] == "uncertain"
    assert len(net.drafts) == 1


def test_follow_up_ends_after_the_limit(api, net, prepared):
    account, post = prepared()
    net.fail_on["/media_publish"] = (500, b"")
    publication = asked(api, account, post)
    work(2)
    assert api.post(f"{URL}/{publication['id']}/check").status_code == 200
    sql("UPDATE publications SET sent_at = now() - interval '27 hours'")
    work(1)
    before = len(net.requests)
    work()
    assert len(net.requests) == before
    assert seen(api, publication)["can_resolve"]


# --- o que não pode ser pedido ---


@pytest.mark.parametrize(
    ("statement", "message"),
    [
        ("UPDATE video_jobs SET duration_ms = 2000", "3 segundos"),
        ("UPDATE video_jobs SET duration_ms = 901000", "15 minutos"),
        ("UPDATE video_jobs SET size_bytes = 314572801", "300 MB"),
        ("UPDATE social_connections SET expires_at = now()", "não vale mais"),
        ("UPDATE social_connections SET scopes = '[\"instagram_basic\"]'", "permissão"),
        ("UPDATE post_drafts SET status = 'draft', approved_at = NULL", "não está aprovado"),
    ],
)
def test_impossible_requests_are_explained(api, net, prepared, statement, message):
    account, post = prepared()
    sql(statement)
    response = ask(api, account, post)
    assert response.status_code == 409 and message in response.json()["detail"]


def test_requests_do_not_mix_accounts_drafts_or_keys(api, net, prepared):
    account, post = prepared()
    other, draft = prepared("tiktok")
    assert "mesma rede" in ask(api, other, post, mode="direct").json()["detail"]
    key = str(uuid.uuid4())
    asked(api, account, post, request_key=key)
    response = ask(api, other, draft, request_key=key)
    assert response.status_code == 409 and "já foi usado" in response.json()["detail"]
    assert api.get(URL, params={"network": "tiktok"}).json()["total"] == 0
    assert api.get(URL, params={"post_id": post["id"]}).json()["total"] == 1


def test_unknown_items_and_wrong_moments(api, net, prepared):
    account, post = prepared()
    nothing = uuid.uuid4()
    assert api.get(f"{URL}/{nothing}").status_code == 404
    assert api.get(f"{URL}/creator/{nothing}").status_code == 404
    assert api.get(f"{URL}/creator/{account['id']}").status_code == 404
    publication = asked(api, account, post)
    assert api.post(f"{URL}/{publication['id']}/check").status_code == 409


def test_publisher_process_starts_and_stops_cleanly(api, net):
    process = subprocess.Popen([sys.executable, "-m", "app.publisher"])
    try:
        deadline = time.monotonic() + 30
        while not base.is_alive() and time.monotonic() < deadline:
            time.sleep(0.2)
        assert base.is_alive()
        process.send_signal(signal.SIGTERM)
        assert process.wait(timeout=20) == 0
    finally:
        process.kill()
    assert not base.is_alive()


# --- cópia de segurança ---

AFTER_RESTORE = Path("/copia/depois-de-restaurar.sql")


def after_restore():
    with get_engine().begin() as connection:
        connection.exec_driver_sql(AFTER_RESTORE.read_text(encoding="utf-8"))


def test_restored_copy_does_not_revive_a_schedule(api, net, prepared):
    account, post = prepared()
    validated(api, account)
    publication = asked(api, account, post, scheduled_for=in_minutes(10))
    after_restore()
    # Mesmo que a hora chegue e a publicação seja ligada de novo.
    sql("UPDATE publications SET due_at = now()")
    assert switch(api).status_code == 200
    work()
    found = seen(api, publication)
    assert found["status"] == "canceled"
    assert "cópia de segurança" in found["message"]
    assert found["events"][-1]["status"] == "canceled"
    assert net.published == []


@pytest.mark.parametrize("status", ["sending", "processing", "publishing"])
def test_restored_copy_never_finishes_an_old_sending(api, net, prepared, status):
    account, post = prepared()
    publication = asked(api, account, post)
    sql(
        "UPDATE publications SET status = :status, remote_id = 'item9', sent_at = now(),"
        " heartbeat_at = now(), next_check_at = now()",
        status=status,
    )
    after_restore()
    [instagram_setting] = [
        item
        for item in api.get(f"{URL}/central").json()["networks"]
        if item["network"] == "instagram"
    ]
    assert instagram_setting["publishing_enabled"] is False
    assert switch(api).status_code == 200
    work()
    # O vídeo está pronto na rede, mas só a pessoa decide.
    assert seen(api, publication)["status"] == "uncertain"
    assert net.published == []


def test_restoring_keeps_what_already_ended(api, net, prepared):
    account, post = prepared()
    publication = asked(api, account, post)
    work()
    before = seen(api, publication)
    assert before["status"] == "published"
    after_restore()
    assert seen(api, publication) == before


def test_migration_goes_back_and_forth(api, net, prepared):
    account, post = prepared()
    asked(api, account, post)
    work()
    try:
        result = run_alembic("downgrade", "0010")
        assert result.returncode == 0, result.stderr
        with get_engine().connect() as connection:
            kinds = connection.scalars(text("SELECT DISTINCT entity_type FROM change_events"))
            assert not {"publication", "integration"} & set(kinds)
    finally:
        assert run_alembic("upgrade", "head").returncode == 0
    assert api.get(f"/api/v1/post-drafts/{post['id']}").json()["status"] == "approved"
    assert api.get("/api/v1/connections").json()[0]["connections"][0]["validated_at"] is None
