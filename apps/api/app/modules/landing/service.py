import uuid
from datetime import UTC, datetime, timedelta
from urllib.parse import urlsplit

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.core.database import flush_or_conflict
from app.core.errors import ConflictError, FieldError, NotFoundError
from app.modules.affiliate_links.models import AffiliateLink
from app.modules.auth.models import AdminUser
from app.modules.content.brief import PLATFORM_NAMES, build_brief
from app.modules.content.claims import IssueKind, find_issues
from app.modules.history.service import Action, EntityType, diff, record
from app.modules.landing.models import LANDING_ID, LandingItem, LandingPage
from app.modules.landing.schemas import (
    MAX_ITEMS,
    ItemUpdate,
    LandingItemOut,
    LandingOut,
    LandingUpdate,
    PublicItem,
    PublicLanding,
)
from app.modules.media.models import MediaAsset, media_products
from app.modules.media.service import read_file
from app.modules.products.models import Product
from app.modules.products.scoring import FRESH_DAYS
from app.modules.products.service import get_active_product

DEFAULT_TITLE = "Minhas ofertas"


# --- leitura ---


def _page(db: Session) -> LandingPage:
    page = db.get(LandingPage, LANDING_ID, populate_existing=True)
    return page or LandingPage(id=LANDING_ID, title=DEFAULT_TITLE, intro="", published=False)


def _items(db: Session, item_id: uuid.UUID | None = None) -> list[LandingItem]:
    query = (
        select(LandingItem)
        .options(
            selectinload(LandingItem.product).options(
                selectinload(Product.links), selectinload(Product.media)
            ),
            selectinload(LandingItem.link),
            selectinload(LandingItem.media),
        )
        .order_by(LandingItem.position, LandingItem.created_at)
        .execution_options(populate_existing=True)
    )
    if item_id:
        query = query.where(LandingItem.id == item_id)
    return list(db.scalars(query))


def _problems(item: LandingItem) -> list[str]:
    if item.product.deleted_at is not None:
        return ["O produto foi excluído."]
    if item.link is None:
        return ["Escolha o link de afiliado."]
    if item.link.deleted_at is not None:
        return ["O link de afiliado foi excluído. Escolha outro."]
    return []


def _usable_image(item: LandingItem) -> MediaAsset | None:
    media = item.media
    return media if media and not media.deleted_at and not media.license_expired else None


def _price_is_fresh(product: Product) -> bool:
    return product.values_checked_at > datetime.now(UTC) - timedelta(days=FRESH_DAYS)


def _warnings(item: LandingItem) -> list[str]:
    warnings = []
    if item.media and not _usable_image(item):
        warnings.append("A imagem foi excluída ou a licença venceu. O produto aparece sem imagem.")
    if item.show_price and item.product.price is None:
        warnings.append("O preço não foi informado e não aparece.")
    elif item.show_price and not _price_is_fresh(item.product):
        warnings.append(
            f"O preço foi conferido há mais de {FRESH_DAYS} dias e não aparece."
            " Confira os valores na página do produto."
        )
    return warnings


def get_landing(db: Session) -> LandingOut:
    page = _page(db)
    items = []
    for item in _items(db):
        item.problems, item.warnings = _problems(item), _warnings(item)
        items.append(LandingItemOut.model_validate(item))
    return LandingOut(title=page.title, intro=page.intro, published=page.published, items=items)


def _public_item(item: LandingItem) -> PublicItem:
    image = _usable_image(item)
    product = item.product
    price_shown = item.show_price and product.price is not None and _price_is_fresh(product)
    return PublicItem(
        id=item.id,
        name=product.name,
        description=item.description,
        platform=product.platform,
        platform_name=PLATFORM_NAMES[product.platform],
        url=item.link.url,
        destination=urlsplit(item.link.url).hostname,
        has_image=image is not None,
        image_credit=image.attribution if image else None,
        price=product.price if price_shown else None,
        price_checked_at=product.values_checked_at if price_shown else None,
    )


def _is_public(item: LandingItem) -> bool:
    return item.visible and not _problems(item)


def public_rows(db: Session) -> list[tuple[PublicItem, MediaAsset | None]]:
    """Os itens visíveis, cada um com a imagem que pode ser mostrada."""
    return [(_public_item(item), _usable_image(item)) for item in _items(db) if _is_public(item)]


def public_landing(db: Session, *, preview: bool = False) -> PublicLanding:
    """O que o visitante vê. A prévia do painel usa os mesmos dados, sem exigir publicação."""
    page = _page(db)
    if not (page.published or preview):
        raise NotFoundError("Página não encontrada.")
    return PublicLanding(
        title=page.title,
        intro=page.intro,
        items=[item for item, _ in public_rows(db)],
    )


def public_image(
    db: Session, item_id: uuid.UUID, *, thumbnail: bool, preview: bool = False
) -> tuple[bytes, str]:
    if not (_page(db).published or preview):
        raise NotFoundError("Arquivo não encontrado.")
    item = next(iter(_items(db, item_id)), None)
    image = _usable_image(item) if item and _is_public(item) else None
    if image is None:
        raise NotFoundError("Arquivo não encontrado.")
    content_type = "image/webp" if thumbnail else image.content_type
    return read_file(db, image.id, thumbnail=thumbnail), content_type


# --- escrita ---


def _confirmation(texts: dict[str, str], facts: str, confirmed: bool) -> datetime | None:
    """O aviso de afiliado é fixo na página, então a falta dele no texto não é um alerta."""
    issues = [
        issue for issue in find_issues(texts, [], facts) if issue.kind is not IssueKind.DISCLOSURE
    ]
    if not issues:
        return None
    if not confirmed:
        found = ", ".join(f"“{issue.excerpt}”" for issue in issues[:5])
        raise FieldError(
            "claims_confirmed",
            f"O texto tem alertas: {found}. Corrija ou confirme que pode comprovar o que escreveu.",
        )
    return datetime.now(UTC)


def update_landing(db: Session, actor: AdminUser, data: LandingUpdate) -> None:
    confirmed_at = _confirmation(
        {"title": data.title, "intro": data.intro}, "", data.claims_confirmed
    )
    page = db.get(LandingPage, LANDING_ID, with_for_update=True)
    before = page or _page(db)
    if data.published and not before.published and not any(map(_is_public, _items(db))):
        raise ConflictError("Adicione ao menos um produto visível, com link, antes de publicar.")
    fields = ("title", "intro", "published")
    changes = diff(
        {field: getattr(before, field) for field in fields},
        {field: getattr(data, field) for field in fields},
    )
    if page is None:
        page = before
        db.add(page)
    if changes:
        for field in fields:
            setattr(page, field, getattr(data, field))
        page.claims_confirmed_at = confirmed_at
        record(
            db, actor, EntityType.LANDING, LANDING_ID, data.title, Action.UPDATED, changes=changes
        )
    db.commit()


def _record_item(
    db: Session,
    actor: AdminUser,
    item: LandingItem,
    name: str,
    action: Action,
    changes: dict | None = None,
) -> None:
    record(
        db,
        actor,
        EntityType.LANDING_ITEM,
        item.id,
        name,
        action,
        product_id=item.product_id,
        changes=changes,
    )


def add_item(db: Session, actor: AdminUser, product_id: uuid.UUID) -> None:
    """Entra oculto: a pessoa confere link, imagem e texto antes de mostrar."""
    get_active_product(db, product_id, lock=True)
    product = db.scalar(
        select(Product)
        .where(Product.id == product_id)
        .options(selectinload(Product.links), selectinload(Product.media))
        .execution_options(populate_existing=True)
    )
    count, last = db.execute(select(func.count(), func.max(LandingItem.position))).one()
    if count >= MAX_ITEMS:
        raise ConflictError(f"A página aceita até {MAX_ITEMS} produtos.")
    image = next((m for m in product.media if m.kind == "image" and not m.license_expired), None)
    item = LandingItem(
        id=uuid.uuid4(),
        product_id=product.id,
        link_id=product.links[0].id if product.links else None,
        media_id=image.id if image else None,
        description="",
        show_price=True,
        visible=False,
        position=(last or 0) + 1,
    )
    db.add(item)
    flush_or_conflict(db, {"uq_landing_items_product_id": "Este produto já está na página."})
    _record_item(db, actor, item, product.name, Action.CREATED)
    db.commit()


def _lock_item(db: Session, item_id: uuid.UUID) -> LandingItem:
    item = db.scalar(select(LandingItem).where(LandingItem.id == item_id).with_for_update())
    if item is None:
        raise NotFoundError("Produto não encontrado na página.")
    return item


def _check_references(db: Session, product_id: uuid.UUID, data: ItemUpdate) -> None:
    if data.link_id and not db.scalar(
        select(AffiliateLink.id).where(
            AffiliateLink.id == data.link_id,
            AffiliateLink.product_id == product_id,
            AffiliateLink.deleted_at.is_(None),
        )
    ):
        raise FieldError("link_id", "Escolha um link deste produto.")
    if data.media_id:
        media = db.scalar(
            select(MediaAsset)
            .join(media_products, media_products.c.media_id == MediaAsset.id)
            .where(
                MediaAsset.id == data.media_id,
                media_products.c.product_id == product_id,
                MediaAsset.kind == "image",
                MediaAsset.deleted_at.is_(None),
            )
        )
        if media is None or media.license_expired:
            raise FieldError("media_id", "Escolha uma imagem deste produto com licença válida.")


def _logged(db: Session, item: LandingItem) -> dict:
    link = item.link_id and db.get(AffiliateLink, item.link_id)
    media = item.media_id and db.get(MediaAsset, item.media_id)
    return {
        "url": link.url if link else None,
        "image": media.title if media else None,
        "description": item.description,
        "show_price": item.show_price,
        "visible": item.visible,
    }


def update_item(db: Session, actor: AdminUser, item_id: uuid.UUID, data: ItemUpdate) -> None:
    item = _lock_item(db, item_id)
    get_active_product(db, item.product_id)
    product = db.scalar(
        select(Product)
        .where(Product.id == item.product_id)
        .options(selectinload(Product.category))
        .execution_options(populate_existing=True)
    )
    _check_references(db, product.id, data)
    if data.visible and data.link_id is None:
        raise FieldError("link_id", "Escolha o link de afiliado antes de mostrar o produto.")
    confirmed_at = _confirmation(
        {"description": data.description}, build_brief(product).facts, data.claims_confirmed
    )
    before = _logged(db, item)
    for field, value in data.model_dump(exclude={"claims_confirmed"}).items():
        setattr(item, field, value)
    item.claims_confirmed_at = confirmed_at
    if changes := diff(before, _logged(db, item)):
        _record_item(db, actor, item, product.name, Action.UPDATED, changes)
    db.commit()


def remove_item(db: Session, actor: AdminUser, item_id: uuid.UUID) -> None:
    """Tira da página. Produto, link e imagem continuam no painel."""
    item = _lock_item(db, item_id)
    name = db.scalar(select(Product.name).where(Product.id == item.product_id))
    _record_item(db, actor, item, name, Action.DELETED)
    db.delete(item)
    db.commit()


def reorder(db: Session, ids: list[uuid.UUID]) -> None:
    items = {item.id: item for item in db.scalars(select(LandingItem).with_for_update())}
    if len(ids) != len(items) or set(ids) != items.keys():
        raise ConflictError("A lista de produtos mudou. Recarregue a página.")
    for position, item_id in enumerate(ids, start=1):
        items[item_id].position = position
    db.commit()
