import uuid
from datetime import UTC, datetime

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, contains_eager

from app.core.database import commit_or_conflict
from app.core.errors import FieldError, NotFoundError
from app.core.types import fold
from app.modules.affiliate_links.models import AffiliateLink
from app.modules.affiliate_links.schemas import AffiliateLinkCreate, AffiliateLinkUpdate
from app.modules.auth.models import AdminUser
from app.modules.history.service import Action, EntityType, diff, record
from app.modules.platforms.rules import InvalidUrlError, Platform, validate_affiliate_url
from app.modules.products.models import Product
from app.modules.products.service import get_active_product

CONFLICTS = {
    "uq_affiliate_links_url_active": (
        "Este link já está cadastrado. Confira também os produtos excluídos."
    )
}


def _validate(platform: str, url: str) -> None:
    try:
        validate_affiliate_url(Platform(platform), url)
    except InvalidUrlError as exc:
        raise FieldError("url", str(exc)) from exc


def _get_with_product(db: Session, link_id: uuid.UUID) -> tuple[AffiliateLink, Product]:
    product_id = db.scalar(select(AffiliateLink.product_id).where(AffiliateLink.id == link_id))
    if product_id is None:
        raise NotFoundError("Link não encontrado.")
    # Trava o produto primeiro, na mesma ordem das demais operações.
    product = get_active_product(db, product_id, lock=True)
    link = db.scalar(
        select(AffiliateLink)
        .where(AffiliateLink.id == link_id, AffiliateLink.deleted_at.is_(None))
        .with_for_update()
    )
    if link is None:
        raise NotFoundError("Link não encontrado.")
    return link, product


def list_links(
    db: Session, *, q: str | None, platform: Platform | None, page: int, page_size: int
) -> tuple[list[AffiliateLink], int]:
    query = (
        select(AffiliateLink)
        .join(AffiliateLink.product)
        .where(AffiliateLink.deleted_at.is_(None), Product.deleted_at.is_(None))
    )
    if platform:
        query = query.where(Product.platform == platform)
    if q:
        query = query.where(
            or_(
                AffiliateLink.url.icontains(q, autoescape=True),
                AffiliateLink.label.icontains(q, autoescape=True),
                Product.search_text.contains(fold(q), autoescape=True),
            )
        )
    total = db.scalar(select(func.count()).select_from(query.subquery()))
    rows = db.scalars(
        query.options(contains_eager(AffiliateLink.product))
        .order_by(AffiliateLink.created_at.desc(), AffiliateLink.id)
        .limit(page_size)
        .offset((page - 1) * page_size)
    )
    return list(rows), total


def add_link(
    db: Session, actor: AdminUser, product: Product, data: AffiliateLinkCreate
) -> AffiliateLink:
    """Prepara o link e o histórico; quem chama já travou o produto e confirma a transação."""
    _validate(product.platform, data.url)
    link = AffiliateLink(
        id=uuid.uuid4(),
        product_id=product.id,
        url=data.url,
        label=data.label or None,
        official_confirmed_at=datetime.now(UTC),
    )
    db.add(link)
    record(
        db,
        actor,
        EntityType.AFFILIATE_LINK,
        link.id,
        product.name,
        Action.CREATED,
        product_id=product.id,
        changes=diff({}, {"url": link.url, "label": link.label}),
    )
    return link


def create_link(
    db: Session, actor: AdminUser, product_id: uuid.UUID, data: AffiliateLinkCreate
) -> AffiliateLink:
    link = add_link(db, actor, get_active_product(db, product_id, lock=True), data)
    commit_or_conflict(db, CONFLICTS)
    return link


def update_link(
    db: Session, actor: AdminUser, link_id: uuid.UUID, data: AffiliateLinkUpdate
) -> AffiliateLink:
    link, product = _get_with_product(db, link_id)
    values = data.model_dump(exclude_unset=True, exclude={"official_confirmed"})
    if "label" in values:
        values["label"] = values["label"] or None
    if "url" in values:
        _validate(product.platform, values["url"])
    changes = diff({field: getattr(link, field) for field in values}, values)
    if changes:
        for field, value in values.items():
            setattr(link, field, value)
        if "url" in changes:
            link.official_confirmed_at = datetime.now(UTC)
        record(
            db,
            actor,
            EntityType.AFFILIATE_LINK,
            link.id,
            product.name,
            Action.UPDATED,
            product_id=product.id,
            changes=changes,
        )
    commit_or_conflict(db, CONFLICTS)
    return link


def delete_link(db: Session, actor: AdminUser, link_id: uuid.UUID) -> None:
    link, product = _get_with_product(db, link_id)
    link.deleted_at = datetime.now(UTC)
    record(
        db,
        actor,
        EntityType.AFFILIATE_LINK,
        link.id,
        product.name,
        Action.DELETED,
        product_id=product.id,
        changes=diff({"url": link.url}, {"url": None}),
    )
    db.commit()
