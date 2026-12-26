"""Pedidos de publicação: o que o administrador liga, confirma, cancela e resolve.

Aqui nada é enviado: o pedido fica no banco e o publicador (engine.py) o executa.
"""

import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import exists, func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session, joinedload, selectinload

from app.core.database import flush_or_conflict
from app.core.errors import ConflictError, FieldError, NotFoundError, ProviderError
from app.modules.auth.models import AdminUser
from app.modules.connections import service as connections
from app.modules.connections.client import PlatformError
from app.modules.connections.models import SocialConnection
from app.modules.history.service import Action, EntityType, diff, record
from app.modules.posts.models import PostDraft
from app.modules.posts.networks import NETWORKS, Network
from app.modules.posts.schemas import PostStatus
from app.modules.posts.service import PostState, get_state, lock_post
from app.modules.products.models import Product
from app.modules.publishing import tiktok
from app.modules.publishing.base import Item, Publisher, is_alive
from app.modules.publishing.instagram import InstagramPublisher
from app.modules.publishing.models import IntegrationSetting, Publication, PublicationEvent
from app.modules.publishing.schemas import (
    ManualPublication,
    PublicationCreate,
    PublishOptions,
    Resolution,
    SettingUpdate,
)

PUBLISHERS: dict[str, Publisher] = {
    Network.INSTAGRAM: InstagramPublisher(),
    Network.TIKTOK: tiktok.TikTokPublisher(),
}
RELEASED = ("failed", "missed", "canceled")
FOLLOWED = ("processing", "uncertain", "inbox")
SCHEDULE_MIN = timedelta(minutes=5)
SCHEDULE_MAX = timedelta(days=30)
REPEATED = "Este rascunho já tem uma publicação nesta conta. Veja na Central."
CONFLICTS = {
    "uq_publications_post_account": REPEATED,
    "uq_publications_video_account": "Este vídeo já tem uma publicação nesta conta."
    " Veja na Central.",
    "uq_publications_request_key": "Este pedido já foi recebido. Veja na Central.",
}


# --- o que está ligado ---


def _setting(db: Session, network: str, *, lock: bool = False) -> IntegrationSetting | None:
    query = select(IntegrationSetting).where(IntegrationSetting.network == network)
    if lock:
        # Quem desliga espera quem está pedindo, e o contrário.
        query = query.with_for_update()
    return db.scalar(query.execution_options(populate_existing=True))


def _modes(connection: SocialConnection) -> list[str]:
    allowed = connections.NETWORKS[connection.network].scopes
    return [
        mode
        for mode, scope in PUBLISHERS[connection.network].modes.items()
        if scope in connection.scopes and scope in allowed
    ]


def _account_problem(connection: SocialConnection | None) -> str | None:
    if connection is None or connection.status == "disconnected":
        return "A conta não está mais conectada."
    network = connections.NETWORKS[connection.network]
    if reason := connections.unavailable_reason(network):
        return reason
    if connections.connection_state(network, connection) in ("expired", "revoked"):
        return "O acesso da conta não vale mais. Conecte de novo em Conexões."
    if not _modes(connection):
        return "Falta a permissão para enviar vídeo. Conecte de novo em Conexões."
    return None


def central(db: Session) -> dict:
    rows = db.scalars(
        select(SocialConnection)
        .where(SocialConnection.status != "disconnected")
        .order_by(SocialConnection.connected_at)
    ).all()
    networks = []
    for network, rules in NETWORKS.items():
        setting = _setting(db, network)
        accounts = [
            {
                "id": connection.id,
                "name": connection.name,
                "state": connections.connection_state(connections.NETWORKS[network], connection),
                "validated": connection.validated_at is not None,
                "modes": _modes(connection),
                "problem": _account_problem(connection),
            }
            for connection in rows
            if connection.network == network
        ]
        usable = [account for account in accounts if account["problem"] is None]
        can_schedule = network == Network.INSTAGRAM
        networks.append(
            {
                "network": network,
                "label": rules.label,
                "publishing_enabled": bool(setting and setting.publishing_enabled),
                "scheduling_enabled": bool(setting and setting.scheduling_enabled),
                "can_schedule": can_schedule,
                "publishing_blocked": None if usable else "Conecte uma conta primeiro.",
                "scheduling_blocked": None
                if any(account["validated"] for account in usable)
                else "Antes, publique uma vez na hora e confirme que viu o resultado na rede.",
                "accounts": accounts,
            }
        )
    return {"publisher_alive": is_alive(), "networks": networks}


def update_setting(db: Session, admin: AdminUser, network: Network, data: SettingUpdate) -> None:
    db.execute(
        insert(IntegrationSetting)
        .values(network=network, publishing_enabled=False, scheduling_enabled=False)
        .on_conflict_do_nothing()
    )
    setting = _setting(db, network, lock=True)
    current = next(item for item in central(db)["networks"] if item["network"] == network)
    before = {
        "publishing_enabled": setting.publishing_enabled,
        "scheduling_enabled": setting.scheduling_enabled,
    }
    publishing = data.publishing_enabled
    scheduling = data.scheduling_enabled and publishing
    if publishing and not setting.publishing_enabled and current["publishing_blocked"]:
        raise ConflictError(current["publishing_blocked"])
    if scheduling and not setting.scheduling_enabled:
        if not current["can_schedule"]:
            raise ConflictError("Nesta rede não há agendamento.")
        if current["scheduling_blocked"]:
            raise ConflictError(current["scheduling_blocked"])
    setting.publishing_enabled = publishing
    setting.scheduling_enabled = scheduling
    after = {"publishing_enabled": publishing, "scheduling_enabled": scheduling}
    if changes := diff(before, after):
        # Identificador fixo por rede: a tabela usa o nome como chave.
        entity_id = uuid.uuid5(uuid.NAMESPACE_DNS, network)
        label = f"Publicação por API: {NETWORKS[network].label}"
        record(db, admin, EntityType.INTEGRATION, entity_id, label, Action.UPDATED, changes=changes)
    # Desligar vale na hora, também para o que já estava na fila.
    if not scheduling:
        stopped = select(Publication).where(
            Publication.network == network, Publication.status == "waiting"
        )
        if publishing:
            stopped = stopped.where(Publication.scheduled)
        for publication in db.scalars(stopped.with_for_update()):
            _finish(db, publication, "canceled", "Você desligou esta função antes do envio.")
    db.commit()


# --- o que impede publicar ---


def blockers(
    db: Session,
    state: PostState,
    connection: SocialConnection | None,
    *,
    mode: str,
    scheduled: bool,
) -> list[str]:
    """Conferido ao pedir e outra vez pelo publicador, pouco antes de enviar."""
    post = state.post
    if post.deleted_at is not None:
        return ["O rascunho foi excluído."]
    if post.status != PostStatus.APPROVED:
        return ["O rascunho não está aprovado."]
    problems = list(state.problems)
    setting = _setting(db, post.network)
    if not setting or not setting.publishing_enabled:
        problems.append("A publicação por API está desligada nesta rede.")
    elif scheduled and not setting.scheduling_enabled:
        problems.append("O agendamento está desligado nesta rede.")
    if problem := _account_problem(connection):
        problems.append(problem)
    elif connection.network != post.network:
        problems.append("A conta não é da mesma rede do rascunho.")
    elif mode not in _modes(connection):
        problems.append("A conta não tem permissão para este tipo de envio.")
    elif scheduled and connection.validated_at is None:
        problems.append("Só dá para agendar em conta já validada com uma publicação sua.")
    if job := post.video_job:
        publisher = PUBLISHERS[post.network]
        seconds = (job.duration_ms or 0) / 1000
        if not publisher.min_seconds <= seconds <= publisher.max_seconds:
            problems.append(
                f"A rede aceita vídeos de {publisher.min_seconds} segundos a"
                f" {publisher.max_seconds // 60} minutos."
            )
        if (job.size_bytes or 0) > publisher.max_bytes:
            problems.append(
                f"O vídeo passa do tamanho aceito, {publisher.max_bytes // 1024 // 1024} MB."
            )
    return problems


def make_item(publication: Publication, size: int, duration_ms: int) -> Item:
    options = PublishOptions.model_validate(publication.options)
    return Item(publication.text, size, duration_ms, publication.mode, options)


def creator(db: Session, connection_id: uuid.UUID) -> tiktok.Creator:
    connection = db.get(SocialConnection, connection_id)
    if connection is None or connection.network != Network.TIKTOK:
        raise NotFoundError("Conta não encontrada.")
    if problem := _account_problem(connection):
        raise ConflictError(problem)
    if "direct" not in _modes(connection):
        raise ConflictError("A publicação direta não está autorizada para esta conta.")
    try:
        return tiktok.creator_info(connections.access(db, connection_id)[1])
    except PlatformError as exc:
        raise ProviderError(str(exc)) from exc
    except (KeyError, TypeError, ValueError, AttributeError) as exc:
        raise ProviderError("A rede respondeu de um jeito inesperado.") from exc


# --- pedidos ---


def add_event(db: Session, publication: Publication) -> None:
    db.add(
        PublicationEvent(
            publication_id=publication.id, status=publication.status, message=publication.message
        )
    )


def _finish(db: Session, publication: Publication, status: str, message: str | None) -> None:
    publication.status = status
    publication.message = message
    publication.next_check_at = None
    publication.finished_at = datetime.now(UTC)
    add_event(db, publication)


def log_change(
    db: Session,
    admin: AdminUser,
    publication: Publication,
    title: str,
    action: Action,
    changes: dict | None = None,
    product_id: uuid.UUID | None = None,
) -> None:
    label = f"{NETWORKS[Network(publication.network)].label}: {title}"
    record(
        db,
        admin,
        EntityType.PUBLICATION,
        publication.id,
        label,
        action,
        product_id=product_id,
        changes=changes,
    )


def _repeated(db: Session, request_key: uuid.UUID, post_id: uuid.UUID) -> uuid.UUID | None:
    found = db.scalar(select(Publication).where(Publication.request_key == request_key))
    if found and found.post_id != post_id:
        raise ConflictError("Este pedido já foi usado. Recarregue a página.")
    return found.id if found else None


def _approved(db: Session, post_id: uuid.UUID, base_revision: int) -> PostState:
    """Com a trava do rascunho: ninguém o edita enquanto o pedido é criado."""
    lock_post(db, post_id)
    state = get_state(db, post_id)
    if state.post.revision != base_revision:
        raise ConflictError(
            "O rascunho mudou depois que você abriu esta tela. Recarregue a página."
        )
    if state.post.status != PostStatus.APPROVED:
        raise ConflictError("O rascunho não está aprovado.")
    return state


def _held_by(db: Session, post_id: uuid.UUID, *, manual_only: bool) -> bool:
    query = select(Publication.id).where(
        Publication.post_id == post_id, Publication.status.not_in(RELEASED)
    )
    if manual_only:
        query = query.where(Publication.mode == "manual")
    return db.scalar(query.limit(1)) is not None


def create(db: Session, admin: AdminUser, data: PublicationCreate) -> uuid.UUID:
    state = _approved(db, data.post_id, data.base_revision)
    if repeated := _repeated(db, data.request_key, data.post_id):
        return repeated
    post = state.post
    now = datetime.now(UTC)
    if _held_by(db, post.id, manual_only=True):
        raise ConflictError("Você já registrou esta publicação como feita por você.")
    scheduled = data.scheduled_for is not None
    if scheduled and not now + SCHEDULE_MIN <= data.scheduled_for <= now + SCHEDULE_MAX:
        raise FieldError("scheduled_for", "Escolha um horário entre 5 minutos e 30 dias à frente.")
    _setting(db, post.network, lock=True)
    connection = db.get(SocialConnection, data.connection_id)
    if problems := blockers(db, state, connection, mode=data.mode, scheduled=scheduled):
        raise ConflictError(" ".join(problems))
    if scheduled and connection.expires_at and connection.expires_at <= data.scheduled_for:
        raise FieldError(
            "scheduled_for", "O acesso da conta vence antes desse horário. Conecte de novo."
        )
    publication = Publication(
        id=uuid.uuid4(),
        request_key=data.request_key,
        post_id=post.id,
        connection_id=connection.id,
        video_job_id=post.video_job_id,
        actor_id=admin.id,
        network=post.network,
        mode=data.mode,
        status="waiting",
        scheduled=scheduled,
        due_at=data.scheduled_for or now,
        post_revision=post.revision,
        account_name=connection.name,
        text=state.text,
        link_url=post.approved_link_url,
        options=data.options.model_dump(),
    )
    if post.network == Network.TIKTOK and data.mode == "direct":
        item = make_item(publication, post.video_job.size_bytes, post.video_job.duration_ms)
        if problem := tiktok.option_problem(creator(db, connection.id), item):
            raise ConflictError(problem)
    db.add(publication)
    flush_or_conflict(db, CONFLICTS)
    add_event(db, publication)
    changes = diff({}, {"account": connection.name, "mode": data.mode})
    if scheduled:
        changes |= diff({}, {"scheduled_for": data.scheduled_for.isoformat()})
    log_change(db, admin, publication, post.title, Action.CREATED, changes, post.product_id)
    db.commit()
    return publication.id


def create_manual(db: Session, admin: AdminUser, data: ManualPublication) -> uuid.UUID:
    """Registra o que o administrador publicou por conta própria, com o pacote."""
    state = _approved(db, data.post_id, data.base_revision)
    if repeated := _repeated(db, data.request_key, data.post_id):
        return repeated
    post = state.post
    if _held_by(db, post.id, manual_only=False):
        raise ConflictError("Este rascunho já tem uma publicação. Veja na Central.")
    if post.video_job_id is None or post.approved_link_url is None:
        raise ConflictError(" ".join(state.problems))
    now = datetime.now(UTC)
    publication = Publication(
        id=uuid.uuid4(),
        request_key=data.request_key,
        post_id=post.id,
        video_job_id=post.video_job_id,
        actor_id=admin.id,
        network=post.network,
        mode="manual",
        status="published",
        source="admin",
        scheduled=False,
        due_at=now,
        post_revision=post.revision,
        text=state.text,
        link_url=post.approved_link_url,
        options={},
        permalink=data.url or None,
        finished_at=now,
    )
    db.add(publication)
    flush_or_conflict(db, CONFLICTS)
    add_event(db, publication)
    changes = diff({}, {"mode": "manual", "permalink": publication.permalink})
    log_change(db, admin, publication, post.title, Action.CREATED, changes, post.product_id)
    db.commit()
    return publication.id


# --- leitura ---


def _with_post(query):
    return query.options(joinedload(Publication.post).joinedload(PostDraft.product))


def list_publications(
    db: Session,
    *,
    status: list[str] | None,
    network: Network | None,
    post_id: uuid.UUID | None,
    page: int,
    page_size: int,
) -> tuple[list[Publication], int]:
    query = select(Publication)
    if status:
        query = query.where(Publication.status.in_(status))
    if network:
        query = query.where(Publication.network == network)
    if post_id:
        query = query.where(Publication.post_id == post_id)
    total = db.scalar(select(func.count()).select_from(query.subquery()))
    rows = db.scalars(
        _with_post(query)
        .order_by(Publication.created_at.desc(), Publication.id)
        .limit(page_size)
        .offset((page - 1) * page_size)
    )
    return list(rows), total


def get_publication(db: Session, publication_id: uuid.UUID) -> Publication:
    publication = db.scalar(
        _with_post(select(Publication).where(Publication.id == publication_id))
        .options(selectinload(Publication.events))
        .execution_options(populate_existing=True)
    )
    if publication is None:
        raise NotFoundError("Publicação não encontrada.")
    return publication


def ready_posts(db: Session) -> list[PostDraft]:
    """Aprovados que ainda não têm publicação em andamento nem concluída."""
    held = exists().where(Publication.post_id == PostDraft.id, Publication.status.not_in(RELEASED))
    return list(
        db.scalars(
            select(PostDraft)
            .join(Product, Product.id == PostDraft.product_id)
            .where(
                PostDraft.status == PostStatus.APPROVED,
                PostDraft.deleted_at.is_(None),
                Product.deleted_at.is_(None),
                ~held,
            )
            .options(selectinload(PostDraft.product))
            .order_by(PostDraft.approved_at.desc())
        )
    )


def can_cancel(publication: Publication) -> bool:
    """Enquanto nada irreversível foi pedido à rede."""
    if publication.status in ("waiting", "sending"):
        return True
    return (
        publication.status == "processing" and not PUBLISHERS[publication.network].upload_publishes
    )


def _validatable(publication: Publication) -> bool:
    return publication.status == "published" and publication.source == "platform"


def describe(db: Session, publications: list[Publication]) -> list[dict]:
    pending = set(
        db.scalars(
            select(SocialConnection.id).where(
                SocialConnection.status == "active", SocialConnection.validated_at.is_(None)
            )
        )
    )
    return [
        {
            **{column.key: getattr(item, column.key) for column in Publication.__table__.columns},
            "title": item.post.title,
            "product": item.post.product,
            "can_cancel": can_cancel(item),
            "can_check": item.status in FOLLOWED and item.remote_id is not None,
            "can_resolve": item.status in ("uncertain", "inbox"),
            "can_validate": _validatable(item) and item.connection_id in pending,
        }
        for item in publications
    ]


# --- decisões ---


def _locked(db: Session, publication_id: uuid.UUID) -> Publication:
    db.execute(select(Publication.id).where(Publication.id == publication_id).with_for_update())
    return get_publication(db, publication_id)


def _log_status(db: Session, admin: AdminUser, publication: Publication, before: str) -> None:
    post = publication.post
    changes = diff({"publication_status": before}, {"publication_status": publication.status})
    log_change(db, admin, publication, post.title, Action.UPDATED, changes, post.product_id)


def cancel(db: Session, admin: AdminUser, publication_id: uuid.UUID) -> None:
    publication = _locked(db, publication_id)
    if not can_cancel(publication):
        raise ConflictError("Não dá mais para cancelar. Recarregue a página.")
    before = publication.status
    _finish(db, publication, "canceled", "Cancelada por você. Nada foi publicado.")
    _log_status(db, admin, publication, before)
    db.commit()


def check_now(db: Session, publication_id: uuid.UUID) -> None:
    """Adianta a próxima consulta à rede. Nunca reenvia."""
    changed = db.execute(
        update(Publication)
        .where(
            Publication.id == publication_id,
            Publication.status.in_(FOLLOWED),
            Publication.remote_id.is_not(None),
        )
        .values(next_check_at=datetime.now(UTC))
    ).rowcount
    if not changed:
        raise ConflictError("Não há o que consultar nesta publicação.")
    db.commit()


def resolve(db: Session, admin: AdminUser, publication_id: uuid.UUID, data: Resolution) -> None:
    publication = _locked(db, publication_id)
    if publication.status not in ("uncertain", "inbox"):
        raise ConflictError("A situação mudou. Recarregue a página.")
    before = publication.status
    if data.published:
        publication.source = "admin"
        publication.permalink = data.url or publication.permalink
        _finish(db, publication, "published", None)
    else:
        _finish(db, publication, "failed", "Você informou que não foi publicada.")
    _log_status(db, admin, publication, before)
    db.commit()


def validate(db: Session, admin: AdminUser, publication_id: uuid.UUID) -> None:
    """O administrador viu a publicação na rede: a conexão com essa conta funciona."""
    publication = get_publication(db, publication_id)
    connection = db.scalar(
        select(SocialConnection)
        .where(SocialConnection.id == publication.connection_id)
        .with_for_update()
    )
    if not _validatable(publication) or connection is None or connection.status != "active":
        raise ConflictError("Só uma publicação confirmada pela rede valida a conta.")
    if connection.validated_at is None:
        connection.validated_at = datetime.now(UTC)
        changes = diff({"validated": False}, {"validated": True})
        label = f"{NETWORKS[Network(connection.network)].label}: {connection.name}"
        record(
            db,
            admin,
            EntityType.INTEGRATION,
            connection.id,
            label,
            Action.UPDATED,
            changes=changes,
        )
    db.commit()
