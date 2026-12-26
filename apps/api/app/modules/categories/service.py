import uuid
from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.database import commit_or_conflict
from app.core.errors import ConflictError, NotFoundError
from app.core.types import fold
from app.modules.auth.models import AdminUser
from app.modules.categories.models import Category
from app.modules.history.service import Action, EntityType, diff, record
from app.modules.products.models import Product

CONFLICTS = {"uq_categories_name_key_active": "Já existe uma categoria com esse nome."}


def list_categories(db: Session) -> list[dict]:
    rows = db.execute(
        select(Category, func.count(Product.id))
        .outerjoin(Product, (Product.category_id == Category.id) & Product.deleted_at.is_(None))
        .where(Category.deleted_at.is_(None))
        .group_by(Category.id)
        .order_by(Category.name_key)
    )
    return [{"id": c.id, "name": c.name, "product_count": count} for c, count in rows]


def _get_for_update(db: Session, category_id: uuid.UUID) -> Category:
    category = db.scalar(
        select(Category)
        .where(Category.id == category_id, Category.deleted_at.is_(None))
        .with_for_update()
    )
    if category is None:
        raise NotFoundError("Categoria não encontrada.")
    return category


def create_category(db: Session, actor: AdminUser, name: str) -> Category:
    category = Category(id=uuid.uuid4(), name=name, name_key=fold(name))
    db.add(category)
    changes = diff({}, {"name": name})
    record(db, actor, EntityType.CATEGORY, category.id, name, Action.CREATED, changes=changes)
    commit_or_conflict(db, CONFLICTS)
    return category


def rename_category(db: Session, actor: AdminUser, category_id: uuid.UUID, name: str) -> Category:
    category = _get_for_update(db, category_id)
    changes = diff({"name": category.name}, {"name": name})
    if changes:
        category.name, category.name_key = name, fold(name)
        record(db, actor, EntityType.CATEGORY, category.id, name, Action.UPDATED, changes=changes)
    commit_or_conflict(db, CONFLICTS)
    return category


def delete_category(db: Session, actor: AdminUser, category_id: uuid.UUID) -> None:
    category = _get_for_update(db, category_id)
    in_use = db.scalar(
        select(func.count())
        .select_from(Product)
        .where(Product.category_id == category_id, Product.deleted_at.is_(None))
    )
    if in_use:
        raise ConflictError(
            f"Categoria em uso por {in_use} produto(s). Mude a categoria deles antes de excluir."
        )
    category.deleted_at = datetime.now(UTC)
    record(db, actor, EntityType.CATEGORY, category.id, category.name, Action.DELETED)
    db.commit()
