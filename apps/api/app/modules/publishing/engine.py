"""Executa os pedidos, um por vez. Roda só no publicador (app/publisher.py).

Duas regras: cada passo é gravado antes do seguinte, e depois do passo que publica nada é
reenviado. Se a resposta se perder, a situação vira "uncertain" e só se consulta a rede.
"""

import hashlib
import logging
import time
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.core.errors import NotFoundError
from app.modules.auth.models import AdminUser
from app.modules.connections import service as connections
from app.modules.connections.client import AccessInvalidError, PlatformError, RefusedError
from app.modules.connections.models import SocialConnection
from app.modules.history.service import Action, diff
from app.modules.posts.models import PostDraft
from app.modules.posts.service import get_state
from app.modules.publishing.base import Watched, mark_alive
from app.modules.publishing.models import Publication
from app.modules.publishing.schemas import PERMALINK
from app.modules.publishing.service import (
    PUBLISHERS,
    add_event,
    blockers,
    log_change,
    make_item,
)
from app.modules.video.jobs import job_path

logger = logging.getLogger(__name__)
# Passou disso, não publica atrasado: o computador provavelmente estava desligado.
GRACE = timedelta(minutes=15)
LOST_AFTER = timedelta(minutes=5)
PROCESSING_LIMIT = timedelta(minutes=30)
# O Instagram descarta em 24 horas o que não foi publicado; depois disso a resposta é definitiva.
FOLLOW_LIMIT = timedelta(hours=26)
LEASE = timedelta(minutes=10)
MAX_INTERVAL = timedelta(minutes=30)
BEAT_SECONDS = 5
NOTHING = "Nada foi publicado."
UNCERTAIN = (
    "A resposta da rede se perdeu. O sistema não reenvia: consulta a rede e espera você conferir."
)
FINAL = ("published", "failed", "missed", "canceled")
UNREADABLE_REPLY = (KeyError, TypeError, ValueError, AttributeError, IndexError)


class _Stopped(Exception):
    """A situação mudou por fora, por exemplo um cancelamento."""


def _now() -> datetime:
    return datetime.now(UTC)


def _move(db: Session, publication: Publication, *expected: str, **values) -> None:
    """Muda só se a situação ainda for a esperada, e grava na hora."""
    if "status" in values and publication.status in FINAL:
        raise _Stopped
    changed = db.execute(
        update(Publication)
        .where(Publication.id == publication.id, Publication.status.in_(expected))
        .values(heartbeat_at=_now(), **values)
        .execution_options(synchronize_session=False)
    ).rowcount
    if not changed:
        db.rollback()
        raise _Stopped
    before = publication.status
    db.refresh(publication)
    if publication.status != before:
        add_event(db, publication)
        logger.info("publicacao id=%s situacao=%s", publication.id, publication.status)
    db.commit()


def _end(db: Session, publication: Publication, status: str, message: str | None, **values) -> None:
    _move(
        db,
        publication,
        publication.status,
        status=status,
        message=message and message[:500],
        next_check_at=None,
        finished_at=_now(),
        **values,
    )


def _fail(db: Session, publication: Publication, message: str) -> None:
    _end(db, publication, "failed", message)


def _doubt(db: Session, publication: Publication) -> None:
    _move(
        db,
        publication,
        publication.status,
        status="uncertain",
        message=UNCERTAIN,
        next_check_at=_now() + timedelta(seconds=15),
        checks=0,
    )


def _published(db: Session, publication: Publication, media_id: str | None, tokens) -> None:
    before = publication.status
    _end(db, publication, "published", None, source="platform", media_id=media_id)
    # Daqui em diante a publicação está registrada; o resto é complemento.
    post = db.get(PostDraft, publication.post_id)
    if publication.actor_id and (admin := db.get(AdminUser, publication.actor_id)):
        changes = diff({"publication_status": before}, {"publication_status": "published"})
        log_change(db, admin, publication, post.title, Action.UPDATED, changes, post.product_id)
        db.commit()
    if media_id:
        try:
            link = PUBLISHERS[publication.network].permalink(media_id, tokens)
        except (PlatformError, *UNREADABLE_REPLY):
            link = None
        if link and PERMALINK.fullmatch(link):
            _move(db, publication, "published", permalink=link[:500])


# --- envio ---


def _claim(db: Session) -> Publication | None:
    while True:
        publication = db.scalar(
            select(Publication)
            .where(Publication.status == "waiting", Publication.due_at <= _now())
            .order_by(Publication.due_at)
            .limit(1)
            .with_for_update(skip_locked=True)
            .execution_options(populate_existing=True)
        )
        if publication is None:
            db.rollback()
            return None
        if publication.due_at < _now() - GRACE:
            message = (
                "O sistema não estava ligado no horário. Nada foi publicado: confirme de novo"
                " se ainda quiser."
            )
            _end(db, publication, "missed", message)
            continue
        _move(db, publication, "waiting", status="sending", message=None, sent_at=_now())
        return publication


def _problems(db: Session, publication: Publication) -> str:
    try:
        state = get_state(db, publication.post_id)
    except NotFoundError as exc:
        return str(exc)
    if (state.post.revision, state.text) != (publication.post_revision, publication.text):
        return "O rascunho mudou depois da sua confirmação."
    return " ".join(
        blockers(
            db,
            state,
            db.get(SocialConnection, publication.connection_id, populate_existing=True),
            mode=publication.mode,
            scheduled=publication.scheduled,
        )
    )


def _sha256(path: Path) -> str:
    with path.open("rb") as content:
        return hashlib.file_digest(content, "sha256").hexdigest()


def send(db: Session, publication: Publication) -> None:
    publisher = PUBLISHERS[publication.network]
    try:
        if problems := _problems(db, publication):
            return _fail(db, publication, f"{problems} {NOTHING}")
        job = get_state(db, publication.post_id).post.video_job
        path = job_path(job.id)
        if _sha256(path) != job.sha256:
            return _fail(db, publication, f"O arquivo do vídeo foi alterado. {NOTHING}")
        item = make_item(publication, path.stat().st_size, job.duration_ms)
        account_id, tokens = connections.access(db, publication.connection_id)
        started = publisher.start(account_id, tokens, item)
        _move(db, publication, "sending", remote_id=started.remote_id)
        if publisher.upload_publishes:
            _move(db, publication, "sending", status="publishing")

        last_beat = time.monotonic()

        def on_read() -> None:
            nonlocal last_beat
            if time.monotonic() - last_beat >= BEAT_SECONDS:
                last_beat = time.monotonic()
                mark_alive()
                _move(db, publication, publication.status)

        with path.open("rb") as content:
            publisher.upload(started, tokens, item, Watched(content, on_read))
        first_check = _now() + timedelta(seconds=5)
        _move(db, publication, publication.status, status="processing", next_check_at=first_check)
    except (PlatformError, NotFoundError, OSError, *UNREADABLE_REPLY) as exc:
        db.rollback()
        if publication.status == "publishing" and not isinstance(exc, RefusedError):
            return _doubt(db, publication)
        known = isinstance(exc, PlatformError | NotFoundError)
        reason = str(exc) if known else "Não foi possível enviar o vídeo."
        if not known:
            logger.warning("envio_interrompido tipo=%s", type(exc).__name__)
        _fail(db, publication, f"{reason} {NOTHING}")


# --- acompanhamento ---


def _claim_check(db: Session) -> Publication | None:
    publication = db.scalar(
        select(Publication)
        .where(
            Publication.status.in_(("processing", "uncertain", "inbox")),
            Publication.next_check_at <= _now(),
        )
        .order_by(Publication.next_check_at)
        .limit(1)
        .with_for_update(skip_locked=True)
        .execution_options(populate_existing=True)
    )
    if publication is None:
        db.rollback()
        return None
    # Reserva a consulta; se o sistema cair no meio, ela volta sozinha.
    _move(
        db,
        publication,
        publication.status,
        next_check_at=_now() + LEASE,
        checks=publication.checks + 1,
    )
    return publication


def _again(db: Session, publication: Publication) -> None:
    age = _now() - publication.sent_at
    if publication.status == "processing":
        if not PUBLISHERS[publication.network].upload_publishes:
            if age > PROCESSING_LIMIT:
                return _fail(db, publication, f"A rede não terminou de processar. {NOTHING}")
        elif age > PROCESSING_LIMIT * 4:
            return _doubt(db, publication)
    wait = min(timedelta(seconds=5 * 2 ** min(publication.checks, 10)), MAX_INTERVAL)
    if publication.status == "processing":
        wait = min(wait, timedelta(minutes=1))
    _move(
        db,
        publication,
        publication.status,
        next_check_at=_now() + wait if age < FOLLOW_LIMIT else None,
    )


def follow(db: Session, publication: Publication) -> None:
    publisher = PUBLISHERS[publication.network]
    try:
        account_id, tokens = connections.access(db, publication.connection_id)
        progress = publisher.follow(publication.remote_id, tokens)
    except (AccessInvalidError, NotFoundError):
        db.rollback()
        if publication.status == "processing" and not publisher.upload_publishes:
            return _fail(db, publication, f"A conta deixou de aceitar o acesso. {NOTHING}")
        message = "Sem acesso à conta para consultar. Confira na rede e registre o que viu."
        status = "inbox" if publication.status == "inbox" else "uncertain"
        return _move(
            db,
            publication,
            publication.status,
            status=status,
            message=message,
            next_check_at=None,
        )
    except (PlatformError, *UNREADABLE_REPLY):
        db.rollback()
        return _again(db, publication)

    if progress.state == "published":
        return _published(db, publication, progress.media_id, tokens)
    if progress.state == "failed":
        return _fail(db, publication, f"{progress.message} {NOTHING}")
    if progress.state == "ready" and publication.status == "processing":
        return _release(db, publication, account_id, tokens)
    if progress.state == "inbox" and publication.status != "inbox":
        message = "O vídeo está na caixa de entrada do TikTok. Conclua no aplicativo."
        _move(db, publication, publication.status, status="inbox", message=message, checks=0)
    _again(db, publication)


def _release(db: Session, publication: Publication, account_id: str, tokens) -> None:
    """O único passo que põe no ar. Confere tudo de novo antes."""
    publisher = PUBLISHERS[publication.network]
    if problems := _problems(db, publication):
        return _fail(db, publication, f"{problems} {NOTHING}")
    _move(db, publication, "processing", status="publishing")
    try:
        media_id = publisher.release(account_id, tokens, publication.remote_id)
    except RefusedError as exc:
        # Há relatos de erro em pedidos que deram certo: a situação do item decide.
        try:
            progress = publisher.follow(publication.remote_id, tokens)
        except (PlatformError, *UNREADABLE_REPLY):
            return _doubt(db, publication)
        if progress.state == "published":
            return _published(db, publication, progress.media_id, tokens)
        if progress.state in ("ready", "failed"):
            return _fail(db, publication, f"{exc} {NOTHING}")
        return _doubt(db, publication)
    except (PlatformError, *UNREADABLE_REPLY):
        return _doubt(db, publication)
    _published(db, publication, media_id, tokens)


# --- laço ---


def _recover(db: Session) -> None:
    """Pedidos cujo envio parou no meio, por queda do sistema."""
    lost = db.scalars(
        select(Publication).where(
            Publication.status.in_(("sending", "publishing")),
            Publication.heartbeat_at < _now() - LOST_AFTER,
        )
    ).all()
    for publication in lost:
        if publication.status == "sending":
            _fail(db, publication, f"O envio foi interrompido. {NOTHING}")
        else:
            _doubt(db, publication)
    db.rollback()


def run_once(db: Session) -> uuid.UUID | None:
    """Faz uma coisa por vez. Devolve o pedido tratado, ou nada quando não há trabalho."""
    try:
        _recover(db)
        if publication := _claim(db):
            send(db, publication)
        elif publication := _claim_check(db):
            follow(db, publication)
    except _Stopped:
        logger.info("publicacao_interrompida")
        return None
    return publication.id if publication else None
