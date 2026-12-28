import uuid
from decimal import Decimal
from enum import StrEnum

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.modules.auth.models import AdminUser
from app.modules.history.models import ChangeEvent


class EntityType(StrEnum):
    PRODUCT = "product"
    AFFILIATE_LINK = "affiliate_link"
    # Eventos gravados na Etapa 2, antes da biblioteca de mídia.
    IMAGE = "image"
    MEDIA = "media"
    CONTENT = "content"
    VIDEO = "video"
    POST_DRAFT = "post_draft"
    LANDING = "landing"
    LANDING_ITEM = "landing_item"
    METRIC = "metric"
    METRIC_IMPORT = "metric_import"
    PRODUCT_IMPORT = "product_import"
    CATEGORY = "category"
    CONNECTION = "connection"
    PUBLICATION = "publication"
    INTEGRATION = "integration"
    SECURITY = "security"


class Action(StrEnum):
    CREATED = "created"
    UPDATED = "updated"
    DELETED = "deleted"
    RESTORED = "restored"
    VALUES_CONFIRMED = "values_confirmed"
    REVOKED = "revoked"


def _plain(value: object) -> object:
    if isinstance(value, Decimal):
        return f"{value:.2f}"
    return value


def diff(before: dict[str, object], after: dict[str, object]) -> dict[str, dict]:
    return {
        field: {"from": _plain(before.get(field)), "to": _plain(value)}
        for field, value in after.items()
        if before.get(field) != value
    }


def record(
    db: Session,
    actor: AdminUser | None,
    entity_type: EntityType,
    entity_id: uuid.UUID,
    label: str,
    action: Action,
    *,
    product_id: uuid.UUID | None = None,
    changes: dict[str, dict] | None = None,
) -> None:
    """Entra na mesma transação da alteração: ou gravam as duas, ou nenhuma."""
    db.add(
        ChangeEvent(
            entity_type=entity_type,
            entity_id=entity_id,
            entity_label=label[:200],
            product_id=product_id,
            action=action,
            changes=changes or {},
            # Sem pessoa: a limpeza automática, que ela ligou.
            actor_id=actor.id if actor else None,
        )
    )


def list_events(
    db: Session,
    *,
    product_id: uuid.UUID | None,
    entity_type: EntityType | None,
    page: int,
    page_size: int,
) -> tuple[list[ChangeEvent], int]:
    query = select(ChangeEvent)
    if product_id:
        query = query.where(ChangeEvent.product_id == product_id)
    if entity_type:
        query = query.where(ChangeEvent.entity_type == entity_type)
    total = db.scalar(select(func.count()).select_from(query.subquery()))
    rows = db.scalars(
        query.order_by(ChangeEvent.id.desc()).limit(page_size).offset((page - 1) * page_size)
    )
    return list(rows), total
