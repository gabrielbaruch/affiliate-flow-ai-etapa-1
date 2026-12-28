import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal

from sqlalchemy import ColumnElement, func, select
from sqlalchemy.orm import Session, selectinload

from app.core.database import commit_or_conflict, flush_or_conflict
from app.core.errors import ConflictError, FieldError, NotFoundError
from app.core.types import fold
from app.modules.affiliate_links.models import AffiliateLink
from app.modules.auth.models import AdminUser
from app.modules.categories.models import Category
from app.modules.content.claims import find_personal_claims
from app.modules.history.service import Action, EntityType, diff, record
from app.modules.platforms.rules import InvalidUrlError, Platform, product_external_id
from app.modules.products.models import Product
from app.modules.products.schemas import (
    FieldSource,
    ProductCreate,
    ProductSort,
    ProductUpdate,
)
from app.modules.products.scoring import Score, calculate_score

CONFLICTS = {
    "uq_products_platform_external_id_active": "Este anúncio já está cadastrado em outro produto."
}
# Dados do anúncio com origem e data registradas. O valor é a coluna do produto.
CHECKED_FIELDS = {
    "name": "name",
    "description": "description",
    "price": "price",
    "image_url": "image_url",
    "category": "category_id",
    "seller": "seller",
    "rating": "rating",
    "commission_percent": "commission_percent",
}
OPTIONAL_TEXTS = ("description", "seller", "image_url", "notes")
RELATED = (
    selectinload(Product.category),
    selectinload(Product.links),
    selectinload(Product.media),
)


@dataclass(frozen=True)
class ProductFilters:
    q: str | None = None
    platform: Platform | None = None
    category_id: uuid.UUID | None = None
    min_price: Decimal | None = None
    max_price: Decimal | None = None
    min_commission: Decimal | None = None
    has_link: bool | None = None
    deleted: bool = False


def score_of(product: Product) -> Score:
    return calculate_score(
        price=product.price,
        commission_percent=product.commission_percent,
        has_link=bool(product.links),
        has_image=any(m.kind == "image" and not m.license_expired for m in product.media),
        has_category=product.category_id is not None,
        values_checked_at=product.values_checked_at,
        now=datetime.now(UTC),
    )


def pending_fields(product: Product) -> list[str]:
    """Dados do anúncio que ninguém informou ainda."""
    pending = [
        field for field, column in CHECKED_FIELDS.items() if getattr(product, column) is None
    ]
    if "image_url" in pending and any(media.kind == "image" for media in product.media):
        pending.remove("image_url")
    if not product.links:
        pending.append("affiliate_url")
    return pending


def new_check(source: FieldSource, checked_at: datetime) -> dict[str, str]:
    return {"source": source.value, "checked_at": checked_at.isoformat()}


# --- leitura ---


def _conditions(filters: ProductFilters) -> list[ColumnElement[bool]]:
    where = [Product.deleted_at.is_not(None) if filters.deleted else Product.deleted_at.is_(None)]
    if filters.q:
        # Cada palavra precisa aparecer, em qualquer ordem.
        where += [
            Product.search_text.contains(word, autoescape=True) for word in fold(filters.q).split()
        ]
    if filters.platform:
        where.append(Product.platform == filters.platform)
    if filters.category_id:
        where.append(Product.category_id == filters.category_id)
    if filters.min_price is not None:
        where.append(Product.price >= filters.min_price)
    if filters.max_price is not None:
        where.append(Product.price <= filters.max_price)
    if filters.min_commission is not None:
        where.append(Product.commission_percent >= filters.min_commission)
    if filters.has_link is not None:
        linked = (
            select(AffiliateLink.id)
            .where(AffiliateLink.product_id == Product.id, AffiliateLink.deleted_at.is_(None))
            .exists()
        )
        where.append(linked if filters.has_link else ~linked)
    return where


ORDERS = {
    ProductSort.RECENT: Product.created_at.desc(),
    ProductSort.NAME: func.lower(Product.name),
    ProductSort.PRICE_ASC: Product.price.asc(),
    ProductSort.PRICE_DESC: Product.price.desc().nulls_last(),
    ProductSort.COMMISSION: Product.commission_percent.desc().nulls_last(),
}


def list_products(
    db: Session, filters: ProductFilters, sort: ProductSort, page: int, page_size: int
) -> tuple[list[Product], int]:
    query = select(Product).where(*_conditions(filters)).options(*RELATED)
    start = (page - 1) * page_size
    if sort is ProductSort.SCORE:
        # A nota depende da data de hoje e é calculada em Python, em um só lugar.
        # Carrega todos os filtrados; adequado para alguns milhares de produtos.
        products = list(db.scalars(query.order_by(Product.created_at.desc(), Product.id)))
        values = {product.id: score_of(product).value for product in products}
        products.sort(key=lambda p: (values[p.id] is None, -(values[p.id] or 0)))
        return products[start : start + page_size], len(products)
    total = db.scalar(select(func.count()).select_from(Product).where(*_conditions(filters)))
    rows = db.scalars(query.order_by(ORDERS[sort], Product.id).limit(page_size).offset(start))
    return list(rows), total


def get_product(db: Session, product_id: uuid.UUID) -> Product:
    """Devolve também produtos excluídos, para consulta e restauração."""
    product = db.scalar(
        select(Product)
        .where(Product.id == product_id)
        .options(*RELATED)
        .execution_options(populate_existing=True)
    )
    if product is None:
        raise NotFoundError("Produto não encontrado.")
    return product


def similar_products(db: Session, product: Product) -> list[Product]:
    """O mesmo produto pode estar em um anúncio e no catálogo, com códigos diferentes."""
    if product.deleted_at is not None:
        return []
    return list(
        db.scalars(
            select(Product)
            .where(
                Product.id != product.id,
                Product.platform == product.platform,
                func.lower(Product.name) == func.lower(product.name),
                Product.deleted_at.is_(None),
            )
            .order_by(Product.created_at)
            .limit(5)
        )
    )


def get_active_product(db: Session, product_id: uuid.UUID, *, lock: bool = False) -> Product:
    query = select(Product).where(Product.id == product_id, Product.deleted_at.is_(None))
    product = db.scalar(query.with_for_update() if lock else query)
    if product is None:
        raise NotFoundError("Produto não encontrado.")
    return product


# --- escrita ---


def _external_id(platform: str, url: str) -> str:
    try:
        return product_external_id(Platform(platform), url)
    except InvalidUrlError as exc:
        raise FieldError("product_url", str(exc)) from exc


def _checked_features(features: list[str]) -> list[str]:
    """Características são fatos do anúncio: opinião ou relato de uso não entra."""
    for feature in features:
        if excerpt := find_personal_claims(feature):
            raise FieldError(
                "features", f'"{excerpt}" é opinião ou relato de uso, não característica.'
            )
    return list(dict.fromkeys(features))


def active_category_name(db: Session, category_id: uuid.UUID | None) -> str | None:
    if category_id is None:
        return None
    # FOR SHARE: impede que a categoria seja excluída enquanto o produto é gravado.
    name = db.scalar(
        select(Category.name)
        .where(Category.id == category_id, Category.deleted_at.is_(None))
        .with_for_update(read=True)
    )
    if name is None:
        raise FieldError("category_id", "Categoria não encontrada.")
    return name


def _category_label(db: Session, category_id: uuid.UUID | None) -> str | None:
    return db.scalar(select(Category.name).where(Category.id == category_id))


def _refresh_search_text(product: Product) -> None:
    product.search_text = fold(
        " ".join(
            filter(
                None,
                (
                    product.name,
                    product.external_id,
                    product.seller,
                    product.notes,
                    *product.features,
                ),
            )
        )
    )


def _record(
    db: Session, actor: AdminUser, product: Product, action: Action, changes: dict | None = None
) -> None:
    record(
        db,
        actor,
        EntityType.PRODUCT,
        product.id,
        product.name,
        action,
        product_id=product.id,
        changes=changes,
    )


def add_product(
    db: Session,
    actor: AdminUser,
    data: ProductCreate,
    checks: dict[str, dict[str, str]] | None = None,
    external_id: str | None = None,
) -> Product:
    """Prepara o produto e o histórico; quem chama confirma a transação.

    `checks` traz a origem e a data de cada dado importado. Sem ele, tudo foi digitado agora.
    `external_id` só vem quando o endereço não diz qual é o anúncio.
    """
    now = datetime.now(UTC)
    values = data.model_dump()
    for field in OPTIONAL_TEXTS:
        values[field] = values[field] or None
    values["features"] = _checked_features(data.features)
    external_id = external_id or _external_id(data.platform, data.product_url)
    category = active_category_name(db, data.category_id)
    filled = [field for field, column in CHECKED_FIELDS.items() if values[column] is not None]
    manual = new_check(FieldSource.MANUAL, now)
    field_checks = {field: (checks or {}).get(field, manual) for field in filled}
    if values["features"] and checks and "features" in checks:
        field_checks["features"] = checks["features"]
    dates = [
        datetime.fromisoformat(field_checks[field]["checked_at"])
        for field in ("price", "commission_percent")
        if field in field_checks
    ]
    product = Product(
        **values,
        id=uuid.uuid4(),
        external_id=external_id,
        field_checks=field_checks,
        # A conferência vale pela data do dado mais antigo.
        values_checked_at=min(dates, default=now),
    )
    _refresh_search_text(product)
    db.add(product)
    flush_or_conflict(db, CONFLICTS)  # o histórico referencia o produto
    logged = {k: v for k, v in values.items() if k != "category_id"} | {"category": category}
    logged["features"] = values["features"] or None
    _record(db, actor, product, Action.CREATED, diff({}, logged))
    return product


def create_product(db: Session, actor: AdminUser, data: ProductCreate) -> Product:
    product = add_product(db, actor, data)
    commit_or_conflict(db, CONFLICTS)
    return get_product(db, product.id)


def update_product(
    db: Session, actor: AdminUser, product_id: uuid.UUID, data: ProductUpdate
) -> Product:
    product = get_active_product(db, product_id, lock=True)
    if data.base_updated_at and data.base_updated_at != product.updated_at:
        raise ConflictError(
            "Este produto foi alterado em outra aba ou tela. Recarregue a página para ver a"
            " versão atual antes de salvar."
        )
    values = data.model_dump(exclude_unset=True, exclude={"base_updated_at"})
    for field in values.keys() & set(OPTIONAL_TEXTS):
        values[field] = values[field] or None
    if "features" in values:
        values["features"] = _checked_features(values["features"])
    external_id = product.external_id
    if "price" in values and values["price"] is None and product.price is not None:
        raise FieldError("price", "Informe o preço. Ele não pode voltar a ficar vazio.")
    if values.get("product_url", product.product_url) != product.product_url:
        external_id = _external_id(product.platform, values["product_url"])
    before = {field: getattr(product, field) for field in values}
    after = dict(values)
    if "category_id" in values:
        if values["category_id"] != product.category_id:
            before["category"] = _category_label(db, product.category_id)
            after["category"] = active_category_name(db, values["category_id"])
        del before["category_id"], after["category_id"]
    changes = diff(before, after)
    if changes:
        for field, value in values.items():
            setattr(product, field, value)
        product.external_id = external_id
        _refresh_search_text(product)
        now = datetime.now(UTC)
        if changes.keys() & {"price", "commission_percent"}:
            product.values_checked_at = now
        checks = dict(product.field_checks)
        for field in changes.keys() & CHECKED_FIELDS.keys():
            checks.pop(field, None)
            if getattr(product, CHECKED_FIELDS[field]) is not None:
                checks[field] = new_check(FieldSource.MANUAL, now)
        if "features" in changes:
            checks.pop("features", None)
        product.field_checks = checks
        _record(db, actor, product, Action.UPDATED, changes)
    commit_or_conflict(db, CONFLICTS)
    return get_product(db, product_id)


def confirm_values(db: Session, actor: AdminUser, product_id: uuid.UUID) -> Product:
    """O usuário conferiu que preço e comissão continuam os mesmos."""
    product = get_active_product(db, product_id, lock=True)
    now = datetime.now(UTC)
    product.values_checked_at = now
    product.field_checks = product.field_checks | {
        field: new_check(FieldSource.MANUAL, now)
        for field in ("price", "commission_percent")
        if getattr(product, field) is not None
    }
    _record(db, actor, product, Action.VALUES_CONFIRMED)
    db.commit()
    return get_product(db, product_id)


def delete_product(db: Session, actor: AdminUser, product_id: uuid.UUID) -> None:
    product = get_active_product(db, product_id, lock=True)
    product.deleted_at = datetime.now(UTC)
    _record(db, actor, product, Action.DELETED)
    db.commit()


def restore_product(db: Session, actor: AdminUser, product_id: uuid.UUID) -> Product:
    product = db.scalar(select(Product).where(Product.id == product_id).with_for_update())
    if product is None:
        raise NotFoundError("Produto não encontrado.")
    if product.deleted_at is None:
        raise ConflictError("O produto não está excluído.")
    changes = {}
    if product.category_id is not None:
        try:
            active_category_name(db, product.category_id)
        except FieldError:
            # A categoria foi excluída nesse meio tempo.
            changes = diff(
                {"category": _category_label(db, product.category_id)}, {"category": None}
            )
            product.category_id = None
    product.deleted_at = None
    _record(db, actor, product, Action.RESTORED, changes)
    commit_or_conflict(db, CONFLICTS)
    return get_product(db, product_id)
