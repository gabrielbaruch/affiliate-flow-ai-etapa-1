import time
from datetime import UTC, datetime, timedelta

import pytest
from celery.contrib.testing.worker import start_worker
from sqlalchemy import func, select, update

from app.modules.auth.models import AdminSession
from app.worker.celery_app import celery_app
from app.worker.tasks import purge_expired_sessions_task


@pytest.fixture
def worker():
    with start_worker(celery_app, perform_ping_check=False, pool="solo", loglevel="WARNING"):
        yield


def test_task_travels_through_redis_and_changes_database(worker, new_client, admin, login, db):
    expired, active = new_client(), new_client()
    login(expired)
    db.execute(update(AdminSession).values(expires_at=datetime.now(UTC) - timedelta(minutes=1)))
    db.commit()
    login(active)

    assert purge_expired_sessions_task.delay().get(timeout=15) == 1
    assert db.scalar(select(func.count()).select_from(AdminSession)) == 1
    assert active.get("/api/v1/auth/me").status_code == 200


def test_system_status_reports_worker_down(client, admin, login):
    login(client)
    checks = client.get("/api/v1/system/status").json()["checks"]
    assert checks == {
        "database": "ok",
        "migrations": "ok",
        "redis": "ok",
        "worker": "error",
        "publisher": "error",
    }


def test_system_status_reports_worker_up(worker, client, admin, login):
    login(client)
    assert client.get("/api/v1/system/status").json()["checks"]["worker"] == "ok"


def test_status_does_not_wait_the_whole_deadline(client, admin, login, worker):
    login(client)
    client.get("/api/v1/system/status")
    start = time.perf_counter()
    assert client.get("/api/v1/system/status").json()["checks"]["worker"] == "ok"
    assert time.perf_counter() - start < 0.7
